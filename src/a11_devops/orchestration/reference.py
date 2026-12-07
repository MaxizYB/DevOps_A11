"""Offline reference pipeline for independent full/incremental/repair verification."""
import argparse,hashlib,json,subprocess,uuid
from pathlib import Path
from a11_devops.common.paths import ROOT
from a11_devops.common.artifacts import save,artifact,configuration_id
from a11_devops.common.contracts import Failure,data_path,validate_request,check_envelope,load_artifact
from a11_devops.echecker.teaching import scan
from a11_devops.mdfixer.teaching import patch,validate

def command(argv, cwd, log):
    log.parent.mkdir(parents=True, exist_ok=True)
    p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=120)
    log.write_text(p.stdout+p.stderr, encoding='utf-8')
    if p.returncode:
        raise Failure('COMMAND_FAILED', f'{argv[0]} failed; see {log.name}')
    return p.stdout.strip()

def snapshot(repo, revision, dest, logs, profile='teaching'):
    sha = command(['git','rev-parse','--verify',revision+'^{commit}'], repo, logs/(dest.name+'-resolve.log'))
    command(['git','clone','--no-hardlinks','--no-checkout',str(repo),str(dest)], repo, logs/(dest.name+'-clone.log'))
    command(['git','checkout','--detach',sha], dest, logs/(dest.name+'-checkout.log'))
    # E8-E10 profile; fail early instead of silently ignoring other targets.
    names = {p.name for p in dest.glob('*.c')}
    if profile == 'teaching':
        if names != {'main.c','helper.c'} or not (dest/'config.h').is_file():
            raise Failure('UNSUPPORTED_PROJECT', 'Expected main.c/helper.c/config.h and explicit Make rules')
    elif profile == 'cjson':
        required = ('cJSON.c', 'cJSON.h', 'cJSON_Utils.c', 'cJSON_Utils.h', 'Makefile')
        if any(not (dest/name).is_file() for name in required):
            raise Failure('UNSUPPORTED_PROJECT', 'Expected cJSON sources and Makefile')
    else:
        raise Failure('UNSUPPORTED_PROFILE', str(profile))
    return sha

def full(project, folder, timeout=120, profile='teaching'):
    from a11_devops.buildchecker.fullcheck import full_check
    build_command = 'make cJSON_Utils.o' if profile == 'cjson' else 'make app'
    report = full_check(project, folder, build_command=build_command, timeout=timeout)
    if report.get('status') != 'SUCCEEDED':
        raise Failure('FULL_CHECK_FAILED', str(report.get('error', report.get('error_code'))))
    return report

def normalized(findings, targets=('main.o','helper.o')):
    return sorted((f['type'],f['target'],f['dependency']) for f in findings if f['target'] in targets)

def execute(request, out, job_id=None, trace_id=None):
    job_id = job_id or 'job-'+uuid.uuid4().hex
    trace_id = trace_id or 'trace-'+uuid.uuid4().hex
    if out.exists() and any(out.iterdir()):
        raise Failure('OUTPUT_EXISTS', 'Use a fresh output directory')
    out.mkdir(parents=True, exist_ok=True)
    result = {'schema_version':'e11e12-1','job_id':job_id,'trace_id':trace_id,'status':'RUNNING','stages':[]}
    result['configuration_id'] = configuration_id()
    from a11_devops.common.deployment import metadata
    result['deployment'] = metadata()
    save(out/'request.json',request)
    save(out/'deployment.json',result['deployment'])
    def stage(name, commit, payload, files=()):
        envelope = {'schema_version':'e11e12-1','job_id':job_id,'trace_id':trace_id,'kind':name,
                    'commit':commit,'configuration_id':result['configuration_id'],
                    'status':'SUCCEEDED','data':payload,
                    'artifacts':[dict(artifact(p,out,job_id),commit=commit,
                                      configuration_id=result['configuration_id']) for p in files]}
        save(out/(name+'.json'),envelope)
        result['stages'].append({'name':name,'artifact':artifact(out/(name+'.json'),out,job_id)})
        return envelope
    try:
        validate_request(request)
        mode=request['mode']
        profile=request.get('project_profile', 'teaching')
        result['project_profile']=profile
        if profile == 'cjson':
            from a11_devops.echecker import cjson as cjson_profile
            from a11_devops.mdfixer import cjson as cjson_repair
            profile_scan, profile_patch, profile_validate = cjson_profile.scan, cjson_repair.patch, cjson_repair.validate
            targets = (cjson_profile.TARGET,)
            snapshot_options = {'profile': profile}
            full_options = {'profile': profile}
        else:
            profile_scan, profile_patch, profile_validate = scan, patch, validate
            targets = ('main.o', 'helper.o')
            snapshot_options = {}
            full_options = {}
        repo=data_path(request['repo'], 'repo')
        base=out/'base-project'; target=out/'target-project'
        base_sha=snapshot(repo,request['base'],base,out/'logs',**snapshot_options)
        target_sha=snapshot(repo,request['target'],target,out/'logs',**snapshot_options)
        result.update(base_commit=base_sha,target_commit=target_sha)
        if mode in ('e11-b','e12'):
            from a11_devops.draft.autobuild import auto_build
            candidate=data_path(request['candidate'], 'candidate')
            if profile == 'cjson':
                broken=data_path(request['broken_dockerfile'], 'broken_dockerfile')
                if (target/'Dockerfile.broken').exists():
                    raise Failure('INVALID_REQUEST', 'Refusing to overwrite upstream Dockerfile.broken')
                # Experiment harness only; upstream repository/commit remain untouched.
                (target/'Dockerfile.broken').write_bytes(broken.read_bytes())
                save(out/'harness-provenance.json', {
                    'scope': 'Experiment-owned Dockerfile, not an upstream file',
                    'broken_sha256': hashlib.sha256(broken.read_bytes()).hexdigest(),
                    'candidate_sha256': hashlib.sha256(candidate.read_bytes()).hexdigest(),
                })
            draft=auto_build(target,candidate,out/'draft-build',request.get('expected_output','1'),timeout=request.get('build_timeout',600))
            if draft['status']!='SUCCEEDED':
                raise Failure('DRAFT_FAILED',draft.get('error','Inspect draft-build logs'))
            stage('draft',target_sha,draft,[out/'draft-build/result.json'])
        if mode in ('e11-a','e12'):
            base_full=full(base,out/'baseline-full',request.get('build_timeout',600),**full_options)
            old=profile_scan(base)
            edges=json.loads((out/'baseline-full/actual-graph.json').read_text())
            projected={t:sorted({e['dependency'] for e in edges if e['target']==t}) for t in targets}
            if projected != old['actual']:
                raise Failure('GRAPH_MISMATCH','BuildChecker baseline differs from GCC observations')
            old['actual']=projected
            old['baseline_source']='BuildChecker actual-graph.json; GCC projection cross-checked'
            save(out/'baseline-cache.json',old)
            baseline=stage('full-check',base_sha,base_full,[out/'baseline-full/actual-graph.json',out/'baseline-full/findings.json',out/'baseline-cache.json'])
            check_envelope(baseline,base_sha,'full-check')
            current=profile_scan(target,old)
            current['baseline_commit']=base_sha
            current['baseline_cache_sha256']=hashlib.sha256((out/'baseline-cache.json').read_bytes()).hexdigest()
            save(out/'incremental-report.json',current)
            reference=full(target,out/'target-full',request.get('build_timeout',600),**full_options)
            if normalized(reference['findings'],targets) != normalized(current['findings'],targets):
                raise Failure('FINDINGS_MISMATCH','Incremental/full object-target findings differ')
            md_envelope=stage('incremental-check',target_sha,current,[out/'incremental-report.json',out/'target-full/findings.json'])
        elif mode == 'e11-b':
            # E11-B still consumes a fixed MD input, separately from A's live output.
            fixed=data_path(request['fixed_report'], 'fixed_report')
            expected = request.get('fixed_report_sha256')
            envelope = load_artifact(fixed, expected) if expected is not None else json.loads(fixed.read_text(encoding='utf-8'))
            check_envelope(envelope,target_sha,'fixed-md')
            current=envelope['data']
            if current.get('commit') != target_sha:
                raise Failure('STALE_REPORT','Fixed report data commit mismatch')
            save(out/'fixed-md-input.json',envelope)
            md_envelope=stage('fixed-md',target_sha,current,[out/'fixed-md-input.json'])
        if mode in ('e11-b','e12'):
            reference=result['stages'][-1]['artifact']
            md_envelope=load_artifact(out/(md_envelope['kind']+'.json'),reference['sha256'])
            check_envelope(md_envelope,target_sha)
            current=md_envelope['data']
            if current.get('commit') != target_sha:
                raise Failure('STALE_REPORT', 'Repair report data commit mismatch')
            before=(target/'Makefile').read_bytes()
            diff,edits=profile_patch(target,current)
            if not diff:
                raise Failure('NO_MISSING_DEPENDENCY','No MD to repair')
            patchfile=out/'candidate.patch';patchfile.write_text(diff,encoding='utf-8')
            save(out/'repair-plan.json',edits)
            stage('repair',target_sha,{'edits':edits,'input_report':artifact(out/(md_envelope['kind']+'.json'),out,job_id)},[patchfile,out/'repair-plan.json'])
            verdict=profile_validate(target,patchfile,out/'validation')
            if not verdict['accepted']:
                raise Failure('REPAIR_REJECTED',str(verdict))
            final=full(target,out/'final-full',request.get('build_timeout',600),**full_options)
            if any(f['type']=='MISSING' for f in final['findings']):
                (target/'Makefile').write_bytes(before)
                raise Failure('RECHECK_FAILED','MD remains; working-copy declaration restored')
            stage('recheck',target_sha,{'validation':verdict,'findings':final['findings'],'patched_makefile_sha256':hashlib.sha256((target/'Makefile').read_bytes()).hexdigest()},[out/'validation/validation.json',out/'final-full/findings.json'])
        result['status']='SUCCEEDED'
    except (Failure,ValueError,OSError,KeyError,subprocess.TimeoutExpired) as exc:
        result.update(status='TIMED_OUT' if isinstance(exc,subprocess.TimeoutExpired) else 'FAILED',error={'code':getattr(exc,'code','EXECUTION_FAILED'),'message':str(exc)})
    private_parts = {'base-project', 'target-project', 'sandbox', 'project'}
    result['artifacts'] = [
        dict(artifact(p, out, job_id),
             commit=result.get('base_commit') if (
                 # Snapshot logs describe the revision checked out for that side.
                 p.relative_to(out).parent == Path('logs')
                 and p.name.startswith('base-project-')
             ) or any(
                 part in {'baseline-full', 'base-project', 'baseline-cache.json', 'full-check.json'}
                 for part in p.relative_to(out).parts
             ) else result.get('target_commit'),
             configuration_id=result['configuration_id'])
        for p in sorted(out.rglob('*'))
        if p.is_file()
        and '.git' not in p.parts
        and not p.is_symlink()
        and p.name != 'request.json'
        and not any(part in private_parts for part in p.relative_to(out).parts)
    ]
    save(out/'result.json',result)
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--request',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();r=execute(json.loads(a.request.read_text(encoding='utf-8')),a.out.resolve());print(json.dumps(r,ensure_ascii=False,indent=2));return 0 if r['status']=='SUCCEEDED' else 1

if __name__=='__main__':raise SystemExit(main())
