"""Run E14's four Compose services on one pinned teaching project."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import uuid
from pathlib import Path

PORTS = {'buildchecker': 18081, 'echecker': 18082, 'draft': 18083, 'mdfixer': 18084}
from a11_devops.orchestration.plans import steps_for
from a11_devops.common.paths import ROOT
from a11_devops.draft.execution import image_id


class DownstreamFailure(ValueError):
    def __init__(self, details):
        self.details = details
        super().__init__(details['message'])


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def container_path(path):
    return '/course/' + path.resolve().relative_to(ROOT.resolve()).as_posix()


def host_path(value):
    if not isinstance(value, str) or not value.startswith('/course/'):
        raise ValueError('Expected /course path')
    path = (ROOT / value[len('/course/'):]).resolve()
    if not path.is_relative_to(ROOT.resolve()):
        raise ValueError('Path escapes repository')
    return path


def command(argv, cwd, log, *, env=None):
    p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=120, env=env)
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(p.stdout + p.stderr, encoding='utf-8')
    if p.returncode:
        raise ValueError(f'{argv[0]} failed; inspect {log}')
    return p.stdout.strip()


def validate_project_profile(project, profile):
    names = {p.name for p in project.glob('*.c')}
    if profile == 'make':
        if not any((project / f).is_file() for f in ('GNUmakefile', 'makefile', 'Makefile')):
            raise ValueError('GNU Make project requires a makefile')
    elif profile == 'teaching':
        if names != {'main.c', 'helper.c'} or not (project / 'config.h').is_file():
            raise ValueError('Unsupported teaching project profile')
    elif profile == 'cjson':
        required = ('cJSON.c', 'cJSON.h', 'cJSON_Utils.c', 'cJSON_Utils.h', 'Makefile')
        if any(not (project / name).is_file() for name in required):
            raise ValueError('Unsupported cJSON project profile')
    else:
        raise ValueError('Unsupported project profile: ' + str(profile))


def snapshot(repo, revision, target, logs, profile='teaching'):
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise ValueError('Use a full Git commit SHA')
    # The source is a trusted, explicitly registered bind-mounted repository.
    # Use a private, short-lived protected Git configuration for this clone only.
    # The upload-pack subprocess can ignore command-line configuration on some
    # Git versions, so the exact worktree and its Git directory are scoped here.
    with tempfile.TemporaryDirectory(prefix='a11-git-') as temporary:
        config = Path(temporary) / 'gitconfig'
        for path in (repo.resolve(), repo.resolve() / '.git'):
            command(['git', 'config', '--file', str(config), '--add', 'safe.directory', str(path)],
                    repo, logs / (target.name + '-trust.log'))
        env = dict(os.environ, GIT_CONFIG_GLOBAL=str(config))
        head = command(['git', 'rev-parse', '--verify', revision + '^{commit}'], repo,
                       logs / (target.name + '-resolve.log'), env=env)
        command(['git', 'clone', '--no-local', '--no-checkout', str(repo), str(target)], repo,
                logs / (target.name + '-clone.log'), env=env)
    command(['git', 'checkout', '--detach', head], target, logs / (target.name + '-checkout.log'))
    validate_project_profile(target, profile)
    return head


def prepare_harness(request, target, candidate, out):
    if request.get('project_profile', 'teaching') != 'cjson':
        if 'broken_dockerfile' in request:
            raise ValueError('broken_dockerfile is only supported for cjson')
        return
    broken = host_path(request['broken_dockerfile'])
    if not broken.is_relative_to((ROOT / 'data').resolve()) or not broken.is_file():
        raise ValueError('broken_dockerfile must be a file inside data/')
    destination = target / 'Dockerfile.broken'
    if destination.exists() or destination.is_symlink():
        raise ValueError('Refusing to overwrite upstream Dockerfile.broken')
    destination.write_bytes(broken.read_bytes())
    save(out / 'harness-provenance.json', {
        'scope': 'Experiment-owned Dockerfile in isolated target snapshot, not upstream',
        'broken_sha256': digest(broken), 'candidate_sha256': digest(candidate),
    })


def call(role, payload, evidence):
    req = urllib.request.Request(f'http://127.0.0.1:{PORTS[role]}/v1/run',
                                 data=json.dumps(payload).encode(),
                                 headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=720) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors='replace')
        save(evidence, {'role': role, 'http': exc.code, 'error': body})
        raise ValueError(f'{role} HTTP {exc.code}: {body}') from exc
    save(evidence, data)
    if data['status'] != 'SUCCEEDED':
        raise ValueError(f'{role} did not succeed')
    return data


def execute(request, out, *, job_id=None, trace_id=None, role_call=None):
    if out.exists():
        raise ValueError('Use a new output directory')
    if not out.resolve().is_relative_to((ROOT / 'work').resolve()):
        raise ValueError('Output must be inside work/')
    repo = host_path(request['repo'])
    plan = steps_for(request)
    candidate = host_path(request['candidate']) if 'draft' in plan else None
    profile = request.get('project_profile', 'make' if request.get('mode') == 'custom' else 'teaching')
    if any(not p.is_relative_to((ROOT / 'data').resolve()) for p in (repo, candidate) if p):
        raise ValueError('Input project and candidate must be in data/')
    out.mkdir(parents=True)
    job = job_id or 'job-' + uuid.uuid4().hex
    trace = trace_id or 'trace-' + uuid.uuid4().hex
    invoke = role_call or call
    result = {'schema_version': 'e14-compose-1', 'job_id': job, 'trace_id': trace,
              'project_profile': profile, 'status': 'RUNNING', 'stages': []}
    save(out / 'request.json', request)

    def payload(project, folder, **extra):
        return {'project': container_path(project), 'out': container_path(folder),
                'job_id': job, 'trace_id': trace, 'project_profile': profile, **extra}

    def stage(name, commit, data):
        item = {'name': name, 'commit': commit, 'job_id': job, 'trace_id': trace, 'status': 'SUCCEEDED', 'data': data}
        path = out / (name + '.json')
        save(path, item)
        result['stages'].append({'name': name, 'artifact': {'uri': path.name, 'sha256': digest(path)}})

    try:
        base = out / 'base-project'
        target = out / 'target-project'
        logs = out / 'logs'
        base_sha = None
        if any(s in plan for s in ('baseline-check', 'full-check', 'incremental-check')):
            base_sha = snapshot(repo, request['base'], base, logs, profile)
            result['base_commit'] = base_sha
        target_sha = snapshot(repo, request['target'], target, logs, profile)
        result['target_commit'] = target_sha
        environment = {}
        if 'draft' not in plan:
            environment.update(image_id=image_id(os.environ.get('A11_PREPARED_IMAGE_ID')), prepared=True)

        def build(project, folder, response):
            options = {'make_targets': request.get('make_targets', [])} if profile == 'make' else {}
            return invoke('buildchecker', payload(project, out / folder, **environment, **options),
                          out / response)

        for name in plan:
            commit = target_sha
            if name == 'draft':
                prepare_harness(request, target, candidate, out)
                data = invoke('draft', payload(target, out / 'draft-build',
                              candidate=container_path(candidate), expected_output=request.get('expected_output', '1'),
                              build_timeout=request.get('build_timeout', 600)), out / 'draft-response.json')
                environment['image_id'] = image_id(data.get('image_id'))
            elif name == 'baseline-check':
                commit = base_sha
                data = build(base, 'baseline-full', 'baseline-response.json')
            elif name == 'target-check':
                data = build(target, 'target-full', 'target-response.json')
            elif name == 'full-check':
                commit = base_sha
                data = {'base': build(base, 'baseline-full', 'baseline-response.json'),
                        'target': build(target, 'target-full', 'target-response.json')}
            elif name == 'incremental-check':
                if profile == 'make':
                    options = dict(make_targets=request.get('make_targets', []), base_commit=base_sha)
                else:
                    options = dict(baseline_graph=container_path(out / 'baseline-full/actual-graph.json'),
                                   target_findings=container_path(out / 'target-full/findings.json'))
                increment = invoke('echecker', payload(target, out / 'incremental', **environment,
                                   base=container_path(base), target_commit=target_sha, **options),
                                   out / 'incremental-response.json')
                data = increment
            elif name == 'repair':
                data = invoke('mdfixer', payload(target, out / 'repair-work', **environment, report=increment['report'],
                              report_sha256=increment['sha256'], target_commit=target_sha), out / 'repair-response.json')
            elif name == 'recheck':
                final = build(target, 'final-full', 'recheck-response.json')
                missing = [x for x in final['result']['findings'] if x['type'] == 'MISSING']
                if missing:
                    raise ValueError(f'Recheck has {len(missing)} missing dependencies')
                data = {'result': final, 'remaining_missing': 0}
            else:
                raise ValueError(f'Unknown stage: {name}')
            stage(name, commit, data)
        result['status'] = 'SUCCEEDED'
    except DownstreamFailure as exc:
        result.update(status='TIMED_OUT' if exc.details['code'] == 'DOWNSTREAM_TIMEOUT' else 'FAILED',
                      error=exc.details)
    except Exception as exc:
        result.update(status='FAILED', error=str(exc))
    result['artifacts'] = [{'uri': path.relative_to(out).as_posix(), 'sha256': digest(path),
                            'bytes': path.stat().st_size} for path in sorted(out.rglob('*'))
                           if path.is_file() and '.git' not in path.parts and not path.is_symlink()]
    save(out / 'result.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--request', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    result = execute(json.loads(args.request.read_text(encoding='utf-8')), args.out.resolve())
    print(json.dumps({'status': result['status'], 'job_id': result['job_id'],
                      'stages': [x['name'] for x in result['stages']],
                      'error': result.get('error')}, ensure_ascii=False))
    return 0 if result['status'] == 'SUCCEEDED' else 1


if __name__ == '__main__':
    sys.exit(main())
