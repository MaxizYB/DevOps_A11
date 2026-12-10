"""Run fixed A11 stage commands in the verified project image on the local engine."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import uuid
import tempfile
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from a11_devops.common.artifacts import save
from a11_devops.common.paths import ROOT, SOURCE_ROOT

ROLES = ('buildchecker', 'echecker', 'mdfixer')
# These are the only host inputs a worker may mount. Paths are relative to its registered job.
STAGES = {
    'baseline-full': ('buildchecker', {'project': 'base-project'}),
    'target-full': ('buildchecker', {'project': 'target-project'}),
    'final-full': ('buildchecker', {'project': 'target-project'}),
    'incremental': ('echecker', {'project': 'target-project', 'base': 'base-project',
                    'baseline_graph': 'baseline-full/actual-graph.json', 'target_findings': 'target-full/findings.json'}),
    'repair-work': ('mdfixer', {'project': 'target-project', 'report': 'incremental/incremental-check.json'}),
}
REGISTRY = Path('/tmp/a11-verified-environments')
WORKER = ("import sys; sys.path.insert(0, '/opt'); "
          "from a11_devops.common.role_server import run_worker; run_worker()")


def image_id(value):
    if not isinstance(value, str) or not re.fullmatch(r'sha256:[0-9a-f]{64}', value):
        raise ValueError('Expected a verified immutable image_id')
    return value


def registration(job_id):
    if not isinstance(job_id, str) or not re.fullmatch(r'job-[0-9a-f]{32}', job_id):
        raise ValueError('Invalid environment job_id')
    return REGISTRY / (job_id + '.json')


def register(data, image, runtime):
    path = registration(data['job_id'])
    record = dict(image_id=image_id(image), runtime=str(runtime), trace_id=data['trace_id'],
                  project_profile=data['project_profile'])
    if path.exists() and json.loads(path.read_text()) != record:
        raise ValueError('Job already has a different verified environment')
    save(path, record)


def worker_paths(role, data, record):
    if (image_id(data.get('image_id')) != record['image_id'] or
            data['trace_id'] != record['trace_id'] or data['project_profile'] != record['project_profile']):
        raise ValueError('Verified environment does not match this job')
    root = Path(record['runtime'])
    output = Path(data['out'])
    stage_role, inputs = STAGES.get(output.name, (None, {}))
    if stage_role != role or output.parent != root or output.resolve() != output:
        raise ValueError('Unexpected stage output for this job')
    if role == 'echecker' and record['project_profile'] == 'make':
        inputs = {'project': 'target-project', 'base': 'base-project'}
    paths = []
    for field, relative in inputs.items():
        path = root / relative
        if data[field] != str(path) or path.resolve(strict=True) != path:
            raise ValueError('Unexpected stage input: ' + field)
        paths.append((path, 'ro'))
    if role == 'mdfixer':
        makefile = root / 'target-project' / 'Makefile'
        if makefile.resolve(strict=True) != makefile:
            raise ValueError('Unexpected repair target')
        paths.append((makefile, 'rw'))
    return output, paths


def cache_entry(work, context, commit):
    if not isinstance(commit, str) or not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ValueError('Invalid history revision')
    namespace = hashlib.sha256(json.dumps(context, sort_keys=True).encode()).hexdigest()
    return work / 'echecker-index' / namespace / commit


def cached_state(work, entry):
    if not entry.is_file():
        return None
    job, folder = json.loads(entry.read_text())
    registration(job)
    if folder not in ('cold-state', 'next-state'):
        raise ValueError('Invalid EChecker history record')
    path = work / 'microservice-jobs' / job / 'evidence/runtime/incremental' / folder
    if path.resolve() != path:
        raise ValueError('Unexpected EChecker history location')
    return path if (path / 'state.json').is_file() else None


def publish_state(entry, job, folder):
    # Independent successful jobs racing for the same key have equivalent inputs.
    entry.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=entry.parent, delete=False) as file:
        json.dump([job, folder], file)
        # Only the job and state kind are indexed. The host evidence scanner reads them.
        os.fchmod(file.fileno(), 0o644)
    os.replace(file.name, entry)


def docker(*args, timeout=30):
    result = subprocess.run(['docker', *args], capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise ValueError('Docker ' + args[0] + ' failed: ' + result.stderr[-3000:])
    return result.stdout.strip()


def execute(role, data):
    if role not in ROLES:
        raise ValueError('Unknown execution role')
    path = registration(data['job_id'])
    if data.get('prepared') is True:
        configured = image_id(os.environ.get('A11_PREPARED_IMAGE_ID'))
        if configured != data['image_id']:
            raise ValueError('Prepared image differs from the operator configuration')
        runtime = ROOT / 'work' / 'microservice-jobs' / data['job_id'] / 'evidence/runtime'
        if runtime.resolve(strict=True) != runtime:
            raise ValueError('Invalid prepared job directory')
        register(data, configured, runtime)
    record = json.loads(path.read_text())
    out, paths = worker_paths(role, data, record)
    # Bind sources are interpreted by the daemon, in host coordinates.
    mounts = json.loads(docker('inspect', '--format', '{{json .Mounts}}', os.environ['HOSTNAME']))
    work = ROOT / 'work'
    host = Path(next(m['Source'] for m in mounts if m['Destination'] == str(work) and m['Type'] == 'bind'))
    args = ['--pull=never', '--network=none', '--cap-drop=ALL', '--security-opt=no-new-privileges',
            '--cpus=1', '--memory=768m', '--pids-limit=128', '--user=0:0', '--workdir=/tmp',
            '--env=A11_ROOT=' + str(ROOT), '--env=A11_ROLE=' + role]
    independent = role == 'echecker' and record['project_profile'] == 'make'
    if independent:
        from a11_devops.echecker.incremental import FORMAT
        request = json.loads((out.parent / 'request.json').read_text())
        if (data['base_commit'] != request['base'] or data['target_commit'] != request['target']
                or data['make_targets'] != request.get('make_targets', [])):
            raise ValueError('EChecker inputs differ from registered request')
        engine = hashlib.sha256()
        for module in ('echecker/incremental.py', 'echecker/preprocessor.py',
                       'buildchecker/fullcheck.py', 'buildchecker/lineage.py'):
            engine.update((SOURCE_ROOT / module).read_bytes())
        context = dict(format=FORMAT, detector=engine.hexdigest(), image=record['image_id'],
                       repo=request['repo'], goals=data['make_targets'])
        data = dict(data, cache_context=context)
        base_entry = cache_entry(work, context, data['base_commit'])
        target_entry = cache_entry(work, context, data['target_commit'])
        prior = cached_state(work, base_entry)
        if prior:
            args.extend(['--volume', f'{host / prior.relative_to(work)}:/tmp/a11-history:ro'])
    if role == 'buildchecker' or independent:
        args.append('--cap-add=SYS_PTRACE')
    for path, mode in [*paths, (out, 'rw')]:
        args.extend(['--volume', f'{host / path.relative_to(work)}:{path}:{mode}'])
    out.mkdir()  # reserve this stage once, also prevents Docker from creating an input by mistake
    name = 'a11-stage-' + uuid.uuid4().hex
    try:
        cid = docker('create', '--name', name, *args, '--entrypoint=python3', record['image_id'],
                     '-I', '-B', '-c', WORKER, json.dumps(data))
        actual = docker('inspect', '--format', '{{.Image}}', cid)
        if actual != record['image_id']:
            raise ValueError('Docker created the worker from a different image')
        # Only A11 detector code crosses this boundary. Compiler, Make, libc and
        # project dependencies come from the verified image.
        docker('cp', str(SOURCE_ROOT), cid + ':/opt/a11_devops')
        reply = json.loads(docker('start', '--attach', cid, timeout=180))
        if docker('inspect', '--format', '{{.State.ExitCode}}', cid) != '0' or reply['status'] != 'SUCCEEDED':
            raise ValueError('Project worker failed')
        if independent:
            if (out / 'cold-state/state.json').is_file():
                publish_state(base_entry, data['job_id'], 'cold-state')
            publish_state(target_entry, data['job_id'], 'next-state')
        reply['execution'] = dict(image_id=actual, container_id=cid, job_id=data['job_id'],
                                  trace_id=data['trace_id'], role=role, stage=out.name)
        return reply
    except subprocess.TimeoutExpired as exc:
        raise ValueError('TIMED_OUT executing project stage') from exc
    finally:
        # A named worker can be removed even if a client call times out before returning its ID.
        subprocess.run(['docker', 'rm', '-f', name], capture_output=True, timeout=30)


def request_execution(role, data):
    image_id(data.get('image_id'))
    req = Request('http://draft:8080/v1/execute/' + role, data=json.dumps(data).encode(),
                  headers={'Content-Type': 'application/json'})
    try:
        with build_opener(ProxyHandler({})).open(req, timeout=245) as response:
            return json.load(response)
    except HTTPError as error:
        with error:
            details = json.load(error)
        raise ValueError(details.get('error', 'Environment execution failed')) from error
