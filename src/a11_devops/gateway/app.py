"""Use the E12 task API to submit jobs to the E14 Compose roles."""

from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from a11_devops.common.paths import ROOT
from a11_devops.orchestration.pipeline import DownstreamFailure, execute, host_path
from a11_devops.common.artifacts import artifact, save
from a11_devops.orchestration.plans import validate_plan as validate_input
from a11_devops.gateway.server import Store, make_server
from a11_devops.common.telemetry import Metrics, log


STAGES = {
    'draft-response.json': 'draft',
    'baseline-response.json': 'full-check',
    'target-response.json': 'full-check',
    'incremental-response.json': 'incremental-check',
    'repair-response.json': 'repair',
    'recheck-response.json': 'recheck',
}
MAX_ATTEMPTS = 3
opener = build_opener(ProxyHandler({}))
metrics = Metrics('a11_jobs', 'service="api"')


def role_call(role, payload, evidence):
    phase = STAGES[evidence.name]
    url = f'http://{role}:8080/v1/run'
    request = Request(url, data=json.dumps(payload).encode(),
                      headers={'Content-Type': 'application/json'})
    fields = dict(job_id=payload['job_id'], trace_id=payload['trace_id'],
                  stage=phase, downstream=role)
    begin = time.monotonic()
    for attempt in range(1, MAX_ATTEMPTS + 1):
        log('api', 'stage_attempt', attempt=attempt, **fields)
        retry = False
        upstream = None
        try:
            with opener.open(request, timeout=660 if role == 'draft' else 270) as response:
                result = json.load(response)
            if result['status'] != 'SUCCEEDED':
                raise ValueError('Role returned an unexpected state')
            save(evidence, result)
            log('api', 'stage_finished', status='SUCCEEDED', attempts=attempt,
                duration_ms=round((time.monotonic() - begin) * 1000), **fields)
            return result
        except HTTPError as exc:
            with exc:
                raw = exc.read(65536).decode(errors='replace')
            upstream = {'http': exc.code, 'response': raw}
            try:
                is_timeout = json.loads(raw).get('error_code') == 'TIMEOUT'
            except (ValueError, AttributeError):
                is_timeout = False
            code = 'DOWNSTREAM_TIMEOUT' if is_timeout else 'DOWNSTREAM_REJECTED'
            message = f'{role} returned HTTP {exc.code}'
        except (URLError, TimeoutError) as exc:
            reason = exc.reason if isinstance(exc, URLError) else exc
            if isinstance(reason, TimeoutError):
                code, message = 'DOWNSTREAM_TIMEOUT', f'{role} timed out'
            else:
                code, message = 'DOWNSTREAM_UNAVAILABLE', f'{role}: {reason}'
                # A read timeout can occur after the role started writing output.
                retry = isinstance(reason, (ConnectionRefusedError, socket.gaierror))
        except (OSError, ValueError, TypeError, KeyError) as exc:
            code, message = 'DOWNSTREAM_RESPONSE_ERROR', f'{role}: {exc}'
        log('api', 'stage_attempt_failed', error_code=code, attempt=attempt, **fields)
        if retry and attempt < MAX_ATTEMPTS:
            time.sleep(0.5)
            continue
        error = dict(code=code, message=message, stage=phase, role=role, attempts=attempt)
        if upstream:
            error['upstream'] = upstream
        save(evidence, error)
        log('api', 'stage_finished', status='TIMED_OUT' if code == 'DOWNSTREAM_TIMEOUT' else 'FAILED',
            error_code=code, attempts=attempt, duration_ms=round((time.monotonic() - begin) * 1000),
            **fields)
        raise DownstreamFailure(error)


def publish(result, runtime, out):
    """Expose the five stage envelopes and patch via the course E12 client."""
    job_id = result['job_id']
    exported = {key: result[key] for key in ('job_id', 'trace_id', 'status', 'project_profile')}
    exported.update(schema_version='e11e12-1', backend='e14-compose-1', artifacts=[], stages=[])
    for key in ('base_commit', 'target_commit'):
        if key in result:
            exported[key] = result[key]

    def read(path):
        return json.loads((runtime / path).read_text())

    def add(path):
        descriptor = artifact(path, out, job_id)
        exported['artifacts'].append(descriptor)
        return descriptor

    if result['status'] == 'SUCCEEDED':
        names = {stage['name'] for stage in result['stages']}
        repair = read('repair.json')['data'] if 'repair' in names else None
        for stage in result['stages']:
            name = stage['name']
            path = out / (name + '.json')
            envelope = read(stage['artifact']['uri'])
            envelope.update(schema_version='e11e12-1', kind=name)
            if name == 'recheck':
                envelope['data'].update(validation=repair['validation'],
                                        findings=envelope['data']['result']['result']['findings'])
            save(path, envelope)
            exported['stages'].append(dict(name=name, artifact=add(path)))
        if repair:
            patch = host_path(repair['patch'])
            if not patch.is_relative_to(runtime) or hashlib.sha256(patch.read_bytes()).hexdigest() != repair['sha256']:
                raise ValueError('Patch is outside this job or changed')
            shutil.copyfile(patch, out / 'candidate.patch')
            add(out / 'candidate.patch')
        built = read('draft.json')['data']['result'] if 'draft' in names else None
        order = {'baseline-check': ['baseline-response.json'], 'target-check': ['target-response.json'],
                 'full-check': ['baseline-response.json', 'target-response.json'],
                 'incremental-check': ['incremental-response.json'], 'repair': ['repair-response.json'],
                 'recheck': ['recheck-response.json']}
        executions = [read(file)['execution'] for stage in result['stages'] for file in order.get(stage['name'], [])]
        verified = built['verification']['image_id'] if built else os.environ['A11_PREPARED_IMAGE_ID']
        if any(row['image_id'] != verified or row['job_id'] != job_id or
               row['trace_id'] != result['trace_id'] for row in executions):
            raise ValueError('Downstream execution differs from the job environment')
        environment = dict(
            image_id=verified, source='draft' if built else 'prepared',
            draft_image_ids=[item['image_id'] for item in (built or {}).get('attempts', []) if 'image_id' in item],
            roles={role: os.environ.get('A11_RUNTIME_IMAGE') for role in ('draft', 'buildchecker', 'echecker', 'mdfixer')},
            draft_image_used_by_downstream=bool(built and executions), executions=executions,
        )
        if read('request.json').get('mode') == 'custom':
            for worker in executions:
                if worker['role'] == 'echecker' and result['project_profile'] == 'make':
                    src = runtime / 'incremental/incremental-check.json'
                    if src.resolve(strict=True) != src:
                        raise ValueError('Unexpected EChecker report path')
                    dest = out / 'incremental-report.json'
                    shutil.copyfile(src, dest)
                    add(dest)
                if worker['role'] != 'buildchecker':
                    continue
                folder = runtime / worker['stage']
                files = [folder / n for n in ('findings.json', 'actual-graph.json', 'declared-graph.json',
                         'processes.json', 'make-db.txt', 'clean.log', 'build-stderr.log')]
                files.extend(sorted((folder / 'trace').glob('t.*')))
                for src in files:
                    if src.resolve(strict=True) != src or not src.is_file():
                        raise ValueError('Unexpected BuildChecker evidence path')
                    dest = out / src.relative_to(runtime)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src, dest)
                    add(dest)
        save(out / 'environment.json', environment)
        add(out / 'environment.json')
    else:
        failure = result.get('error')
        exported['error'] = failure if isinstance(failure, dict) else {
            'code': 'PIPELINE_FAILED', 'message': str(failure),
        }
    save(out / 'result.json', exported)
    return exported


def run(request, out, job_id, trace_id):
    log('api', 'job_started', job_id=job_id, trace_id=trace_id)
    runtime = out / 'runtime'
    request = dict(request, target=request['target'].lower())
    if 'base' in request:
        request['base'] = request['base'].lower()
    result = execute(request, runtime, job_id=job_id, trace_id=trace_id, role_call=role_call)
    return publish(result, runtime, out)


def finished(state):
    seconds = (datetime.fromisoformat(state['finished_at'])
               - datetime.fromisoformat(state['started_at'])).total_seconds()
    metrics.observe(state['status'], max(seconds, 0))
    log('api', 'job_finished', job_id=state['job_id'], trace_id=state['trace_id'],
        status=state['status'], error_code=state.get('error', {}).get('code'),
        duration_ms=round(seconds * 1000))


if __name__ == '__main__':
    from a11_devops.common.deployment import metadata
    deployment = dict(metadata(), backend='a11-microservice-e14', runtime_image=os.environ.get('A11_RUNTIME_IMAGE'))
    store = Store(ROOT / 'work' / 'microservice-jobs', executor=run,
                  validator=validate_input, finished=finished)
    with make_server('0.0.0.0', 8080, store, deployment, metrics=metrics.render) as http:
        http.serve_forever()
