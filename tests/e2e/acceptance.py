"""Run the real unified stack on a fresh synthetic project; never touch a running deployment."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import uuid
from urllib.request import urlopen

from a11_devops.gateway.client import collect
from a11_devops.common.artifacts import save
from scripts.verify_evidence import verify

ROOT = Path(__file__).resolve().parents[2]

def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return str(sock.getsockname()[1])

def require_project_environment(dataset):
    """Both revisions need a system header that only the candidate recipe installs."""
    repo = dataset / 'repo'
    request = json.loads((dataset / 'request.json').read_text())
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=repo, text=True).strip()
    git('checkout', '--detach', request['base'])
    helper = repo / 'helper.c'
    helper.write_text('#include <a11_job_environment.h>\n' + helper.read_text())
    git('commit', '-am', 'Require the candidate-only build dependency')
    request['base'] = git('rev-parse', 'HEAD')
    git('cherry-pick', request['target'])
    request['target'] = git('rev-parse', 'HEAD')
    candidate = dataset / 'candidate.Dockerfile'
    candidate.write_text(candidate.read_text().replace(
        'RUN make app', 'RUN touch /usr/local/include/a11_job_environment.h\nRUN make app'))
    save(dataset / 'request.json', request)
    return request


def run(out, image, monitoring=True):
    out=out.resolve()
    if not out.is_relative_to(ROOT/'work') or out.exists():
        raise ValueError('Use a fresh output directory under work/')
    out.mkdir(parents=True)
    (out/'data').mkdir(); (out/'work').mkdir()
    project='a11-acceptance-'+uuid.uuid4().hex[:12]
    env=dict(os.environ,A11_ROOT=str(out),A11_ROOT_DIR=str(out),A11_IMAGE=image,
             COMPOSE_PROJECT_NAME=project,A11_API_PORT=free_port(),A11_PROM_PORT=free_port(),A11_GRAFANA_PORT=free_port())
    env['GRAFANA_ADMIN_PASSWORD'] = secrets.token_urlsafe(24)
    env['A11_PREPARED_IMAGE_ID'] = subprocess.check_output(
        ['docker','image','inspect','--format','{{.Id}}',image], text=True).strip()
    dc=['docker','compose','-p',project,'-f',str(ROOT/'deploy/compose.yaml')]
    if monitoring: dc+=['--profile','monitoring']
    base='http://127.0.0.1:'+env['A11_API_PORT']
    prom='http://127.0.0.1:'+env['A11_PROM_PORT']
    commands=[]; summary={'passed':False,'project':project,'image':image,'monitoring':monitoring,'scenarios':{}}
    def command(args, name, required=True, timeout=900):
        commands.append({'argv':args,'output':name+'.log'});save(out/'commands.json',commands)
        with (out/(name+'.log')).open('w') as log:
            p=subprocess.run(args,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=timeout)
        if required and p.returncode:raise RuntimeError(f'{name} failed; see {out/name}.log')
        return p.returncode
    def wait_query(name, expression, expected, timeout=90):
        from urllib.parse import urlencode
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            try:
                with urlopen(prom+'/api/v1/query?'+urlencode({'query':expression}),timeout=5) as resp:
                    result=json.load(resp)
                values=[float(item['value'][1]) for item in result['data']['result']]
                if values==[expected]:save(out/(name+'.json'),result);return
            except (OSError,ValueError,KeyError):pass
            time.sleep(2)
        raise RuntimeError('Prometheus sample not observed: '+name)
    try:
        command([sys.executable,'-m','a11_devops.dev.prepare','--container-paths','--dataset-name','acceptance',
                 '--python-image','python:3.13-slim@sha256:f82c96458eedc847b233e582eb31336f4954b39cae020b6dcf5b3ed0e5cbcd74'], 'prepare')
        request=require_project_environment(out/'data/acceptance')
        # Negative control: the same header lookup fails with the platform GCC.
        probe = command(['docker','run','--rm','--network=none','--entrypoint=gcc',image,
                         '-E','-x','c','-include','a11_job_environment.h','/dev/null'],
                        'platform-header-control', required=False)
        assert probe == 1 and 'a11_job_environment.h: No such file' in (out/'platform-header-control.log').read_text()
        command(dc+['config','--quiet'],'compose-config')
        command(dc+['up','-d','--wait','--wait-timeout','150'],'compose-up')
        if monitoring:
            wait_query('initial-api-up','up{job="a11-api"}',1)
            wait_query('initial-echecker-up','up{job="a11-echecker"}',1)
            deadline=time.monotonic()+90
            while True:
                try:
                    with urlopen('http://127.0.0.1:'+env['A11_GRAFANA_PORT']+'/api/health',timeout=5) as response:
                        health=json.load(response)
                    if health.get('database')=='ok':
                        save(out/'grafana-health.json',health);break
                except (OSError,ValueError):pass
                if time.monotonic()>=deadline:raise RuntimeError('Grafana did not become ready')
                time.sleep(2)
        for scenario in ('normal','down','recovered'):
            if scenario=='down':
                command(dc+['stop','echecker'],'stop-echecker')
                if monitoring:wait_query('fault-echecker-down','up{job="a11-echecker"}',0)
            if scenario=='recovered':
                command(dc+['up','-d','--wait','--wait-timeout','90','echecker'],'restart-echecker')
                if monitoring:wait_query('recovered-echecker-up','up{job="a11-echecker"}',1)
            state=collect(base,request,project+'-'+scenario,out/scenario,900,
                          'DOWNSTREAM_UNAVAILABLE' if scenario=='down' else None)
            summary['scenarios'][scenario]=state
            if scenario!='down':
                runtime=out/'work/microservice-jobs'/state['job_id']/'evidence/runtime'
                save(out/(scenario+'-runtime-verified.json'),verify(runtime))
                evidence = out/scenario/'downloads'
                environment = json.loads((evidence/'environment.json').read_text())
                verified = json.loads((evidence/'draft.json').read_text())['data']['result']['verification']['image_id']
                workers = environment['executions']
                assert [w['stage'] for w in workers] == [
                    'baseline-full', 'target-full', 'incremental', 'repair-work', 'final-full']
                assert environment['draft_image_used_by_downstream'] and all(
                    w['image_id'] == verified and w['job_id'] == state['job_id'] for w in workers)
                assert len({w['container_id'] for w in workers}) == 5
                findings=json.loads((out/scenario/'check.json').read_text())
                expected=[{'type':'REDUNDANT','target':'main.o','dependency':'unused.h'}]
                actual=sorted((f['type'],f['target'],f['dependency']) for f in findings['findings_after'])
                assert actual==sorted((f['type'],f['target'],f['dependency']) for f in expected), actual
            else:
                assert state['error']['attempts']==3 and state['error']['stage']=='incremental-check'
        assert len({s['job_id'] for s in summary['scenarios'].values()})==3
        if monitoring:
            wait_query('final-success-count','a11_jobs_total{job="a11-api",status="succeeded"}',2)
            wait_query('final-failed-count','a11_jobs_total{job="a11-api",status="failed"}',1)
            wait_query('final-api-up','up{job="a11-api"}',1)
        # Only main.o is requested; its inputs are present in the prepared image.
        for steps in (['target-check'], ['target-check', 'baseline-check']):
            custom = dict(mode='custom', repo=request['repo'], target=request['target'],
                          make_targets=['main.o'], steps=steps)
            if 'baseline-check' in steps:
                custom['base'] = request['base']
            folder = out / ('custom-' + str(len(steps)))
            collect(base, custom, project + folder.name, folder, 240)
            env_report = json.loads((folder/'downloads/environment.json').read_text())
            assert env_report['source'] == 'prepared' and env_report['image_id'] == env['A11_PREPARED_IMAGE_ID']
            assert [r['stage'] for r in env_report['executions']] == ['target-full', 'baseline-full'][:len(steps)]
            assert (folder/'downloads/target-full/actual-graph.json').is_file()
        # Exercise the exact client probe shipped to operators, before stopping BC.
        with (ROOT / 'deploy/release/smoke.py').open() as probe:
            with (out / 'release-smoke.log').open('w') as log:
                subprocess.run([*dc, 'exec', '-T', 'api', 'python3', '-'], stdin=probe,
                               stdout=log, stderr=subprocess.STDOUT, env=env, check=True, timeout=360)
        # A cold EC run and a continuation with BC actually stopped.
        command(dc+['stop','buildchecker'], 'stop-buildchecker')
        for index in range(2):
            previous = request['base'] if index == 0 else request['target']
            custom = dict(mode='custom', repo=request['repo'], target=request['target'],
                          base=previous, make_targets=['main.o'], steps=['incremental-check'])
            folder = out / f'independent-ec-{index}'
            collect(base, custom, project + folder.name, folder, 240)
            report = json.loads((folder/'downloads/incremental-report.json').read_text())['data']
            assert report['base_commit'] == previous and report['cache_hit'] == bool(index)
            assert 'main.c' in report['actual']['main.o']
            if index:
                assert not report['natural'] and not report['forced'] and report['reused'] == ['main.o']
        summary['passed']=True
    except Exception as exc:
        summary['error']=str(exc)
        raise
    finally:
        try:
            command(dc+['logs','--timestamps','--no-color'],'services',required=False,timeout=60)
        finally:
            code=command(dc+['down','--volumes','--remove-orphans'],'compose-down',required=False,timeout=90)
            if code:summary['passed']=False;summary['cleanup_error']='Compose down failed'
            save(out/'summary.json',summary)
    if not summary['passed']:raise RuntimeError('acceptance did not pass')
    return summary

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=ROOT/'work'/('acceptance-'+uuid.uuid4().hex));p.add_argument('--image',default=os.environ.get('A11_IMAGE','a11-platform:dev'));p.add_argument('--without-monitoring',action='store_true');a=p.parse_args()
    run(a.out,a.image,not a.without_monitoring);print('Acceptance passed:',a.out)
