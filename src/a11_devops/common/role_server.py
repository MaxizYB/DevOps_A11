"""One HTTP boundary per E14 teaching capability, using the existing implementations."""
import hashlib
import json
import os
import subprocess
import sys
import time
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from a11_devops.common.paths import ROOT
from a11_devops.draft import execution
from a11_devops.echecker import incremental
from a11_devops.echecker.teaching import scan
from a11_devops.mdfixer.teaching import patch, validate
from a11_devops.draft.autobuild import auto_build
from a11_devops.buildchecker.fullcheck import full_check
from a11_devops.echecker import cjson as cjson_profile
from a11_devops.mdfixer import cjson as cjson_repair
from a11_devops.common.telemetry import Metrics

ROLE = os.environ.get('A11_ROLE', os.environ.get('E14_ROLE', ''))
METRICS = Metrics('a11_stage_requests', f'service="{ROLE}"')


def local(value, area='work'):
    path = Path(value).resolve()
    allowed = ROOT / area
    if path == allowed or not path.is_relative_to(allowed):
        raise ValueError(f'Path must be inside {allowed}')
    return path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def mark_safe(repo):
    """The compose host may create snapshots as a different UID than this role."""
    subprocess.run(['git', 'config', '--global', '--add', 'safe.directory', str(repo)],
                   check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def profile_tools(profile):
    if profile == 'teaching':
        return scan, patch, validate, ('main.o', 'helper.o'), 'make app'
    if profile == 'cjson':
        return cjson_profile.scan, cjson_repair.patch, cjson_repair.validate, (cjson_profile.TARGET,), 'make cJSON_Utils.o'
    raise ValueError('Unsupported project profile: ' + str(profile))


def run_local(data, *, reserved=False):
    project = local(data['project'])
    out = local(data['out'])
    profile = data.get('project_profile', 'teaching')
    if ROLE in ('buildchecker', 'echecker') and profile == 'make':
        build_command = ' '.join(['make', *data['make_targets']])
    else:
        profile_scan, profile_patch, profile_validate, targets, build_command = profile_tools(profile)
    mark_safe(project)
    if out.exists() and not (reserved and out.is_dir() and not any(out.iterdir())):
        raise ValueError('Output already exists')
    if ROLE == 'buildchecker':
        result = full_check(project, out, build_command=build_command)
        if result['status'] != 'SUCCEEDED':
            raise ValueError('BUILDCHECKER_' + result['status'] + ': ' + str(result.get('error')))
        return {'status': 'SUCCEEDED', 'result': result, 'artifact': str(out / 'findings.json')}
    if ROLE == 'echecker':
        base = local(data['base'])
        mark_safe(base)
        if profile == 'make':
            if incremental.revision(base) != data['base_commit'] or incremental.revision(project) != data['target_commit']:
                raise ValueError('EChecker checkout/commit mismatch')
            out.mkdir(parents=True, exist_ok=reserved)
            current = incremental.check(base, project, data['make_targets'], out, data['cache_context'],
                                        history=Path('/tmp/a11-history'), job=data['job_id'],
                                        workspace=Path('/tmp/a11-ec-build'))
        else:
            baseline_graph = local(data['baseline_graph'])
            target_findings = local(data['target_findings'])
            old = profile_scan(base)
            graph = json.loads(baseline_graph.read_text())
            projected = {t: sorted({e['dependency'] for e in graph if e['target'] == t}) for t in targets}
            if old['actual'] != projected:
                raise ValueError('Baseline BuildChecker/GCC graph mismatch')
            old['actual'] = projected
            current = profile_scan(project, old)
            reference = json.loads(target_findings.read_text())
            normalize = lambda fs: sorted((x['type'], x['target'], x['dependency']) for x in fs
                                          if x['target'] in targets)
            if reference['status'] != 'SUCCEEDED' or normalize(current['findings']) != normalize(reference['findings']):
                raise ValueError('Incremental/full findings mismatch')
            out.mkdir(parents=True, exist_ok=reserved)
            save(out / 'baseline-cache.json', old)
        envelope = {'schema_version': 'e11e12-1', 'kind': 'incremental-check',
                    'status': 'SUCCEEDED', 'commit': data['target_commit'],
                    'job_id': data['job_id'], 'trace_id': data['trace_id'],
                    'project_profile': profile, 'data': current}
        if current['commit'] != data['target_commit']:
            raise ValueError('Target commit mismatch')
        save(out / 'incremental-check.json', envelope)
        return {'status': 'SUCCEEDED', 'report': str(out / 'incremental-check.json'),
                'sha256': sha(out / 'incremental-check.json'), 'findings': current['findings']}
    if ROLE == 'mdfixer':
        report = local(data['report'])
        if sha(report) != data['report_sha256']:
            raise ValueError('Report transfer hash mismatch')
        envelope = json.loads(report.read_text())
        if (envelope['schema_version'], envelope['kind'], envelope['status'],
            envelope['commit'], envelope['job_id'], envelope['trace_id']) != (
                'e11e12-1', 'incremental-check', 'SUCCEEDED', data['target_commit'],
                data['job_id'], data['trace_id']):
            raise ValueError('Report identity mismatch')
        if envelope.get('project_profile', 'teaching') != profile:
            raise ValueError('Report project profile mismatch')
        out.mkdir(parents=True, exist_ok=reserved)
        diff, edits = profile_patch(project, envelope['data'])
        if not diff:
            raise ValueError('No missing dependency to repair')
        candidate = out / 'candidate.patch'
        candidate.write_text(diff, encoding='utf-8')
        save(out / 'repair-plan.json', edits)
        verdict = profile_validate(project, candidate, out / 'validation')
        if not verdict['accepted']:
            raise ValueError('Patch rejected: ' + str(verdict))
        return {'status': 'SUCCEEDED', 'patch': str(candidate),
                'sha256': sha(candidate), 'validation': verdict}
    raise ValueError('Unknown role')


def run_worker():
    data = json.loads(sys.argv[1])
    print(json.dumps(run_local(data, reserved=True)))


def run(data):
    if ROLE == 'draft':
        if 'image_id' in data:
            raise ValueError('DRAFT selects the verified image for a new job')
        execution.registration(data['job_id'])
        project = local(data['project'])
        out = local(data['out'])
        candidate = local(data['candidate'], 'data')
        result = auto_build(project, candidate, out, data.get('expected_output', '1'),
                            timeout=float(data.get('build_timeout', 600)), stage_tools=True)
        if result['status'] != 'SUCCEEDED':
            raise ValueError('DRAFT_' + result['status'] + ': ' + str(result.get('error')))
        image = result['verification']['image_id']
        execution.register(data, image, out.parent)
        return {'status': 'SUCCEEDED', 'image_id': image, 'result': result, 'artifact': str(out / 'result.json')}
    return execution.request_execution(ROLE, data)


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, data):
        body = (json.dumps(data, ensure_ascii=False) + '\n').encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/health':
            self.reply(200, {'status': 'ok', 'role': ROLE})
        elif self.path == '/metrics':
            body = METRICS.render().encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; version=0.0.4; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.reply(404, {'error': 'NOT_FOUND'})

    def do_POST(self):
        worker_role = self.path.removeprefix('/v1/execute/')
        execute_worker = ROLE == 'draft' and worker_role in execution.ROLES and self.path.startswith('/v1/execute/')
        if self.path != '/v1/run' and not execute_worker:
            self.reply(404, {'error': 'NOT_FOUND'})
            return
        start = time.monotonic()
        data = {}
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length < 1 or length > 100000:
                raise ValueError('Invalid request size')
            value = json.loads(self.rfile.read(length))
            if not isinstance(value, dict):
                raise ValueError('Request must be a JSON object')
            data = value
            result = execution.execute(worker_role, data) if execute_worker else run(data)
            METRICS.observe('succeeded', time.monotonic() - start)
            print(json.dumps({'role': ROLE, 'job_id': data.get('job_id'),
                              'trace_id': data.get('trace_id'), 'status': 'SUCCEEDED',
                              'elapsed_ms': round((time.monotonic()-start)*1000)}), flush=True)
        except Exception as exc:
            traceback.print_exc()
            code = 'TIMEOUT' if 'TIMED_OUT' in str(exc) else type(exc).__name__.upper()
            METRICS.observe('timed_out' if code == 'TIMEOUT' else 'failed', time.monotonic() - start)
            print(json.dumps({'role': ROLE, 'job_id': data.get('job_id'),
                              'trace_id': data.get('trace_id'), 'status': 'FAILED',
                              'error_code': code, 'elapsed_ms': round((time.monotonic()-start)*1000)}), flush=True)
            self.reply(422, {'status': 'FAILED', 'role': ROLE, 'error_code': code, 'error': str(exc)})
        else:
            self.reply(200, result)


if __name__ == '__main__':
    if ROLE not in {'draft', 'buildchecker', 'echecker', 'mdfixer'}:
        raise SystemExit('Invalid E14_ROLE')
    HTTPServer(('0.0.0.0', 8080), Handler).serve_forever()
