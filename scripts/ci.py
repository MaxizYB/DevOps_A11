"""One reproducible quality gate: test the same image that the product deploys."""
import json, os, subprocess, sys, uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('A11_CI_OUT',str(ROOT/'work'/('ci-'+uuid.uuid4().hex)))).resolve()
IMAGE=os.environ.get('A11_IMAGE','a11-platform:ci')

def main():
    OUT.mkdir(parents=True,exist_ok=False)
    env=dict(os.environ,PYTHONPATH=f'{ROOT}/src:{ROOT}',A11_IMAGE=IMAGE,A11_ROOT=str(ROOT),PYTHONDONTWRITEBYTECODE='1')
    records=[]; result={'passed':False,'source_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'checks':records}
    def run(name,args):
        with (OUT/(name+'.log')).open('w') as log:
            code=subprocess.run(args,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT).returncode
        records.append({'name':name,'exit_code':code});print(name,code,flush=True)
        if code:raise RuntimeError(f'{name} failed: {OUT/name}.log')
    try:
        run('syntax',[sys.executable,'-m','compileall','-q','src','scripts','tests'])
        run('source-scan',[sys.executable,'scripts/secret_scan.py','.','--history'])
        run('build',['make','build']);(OUT/'image.json').write_bytes(subprocess.check_output(['docker','image','inspect',IMAGE]))
        run('image-scan',[sys.executable,'scripts/secret_scan.py','.','--image',IMAGE])
        run('image-tests',['docker','run','--rm','--network','none','--cap-add','SYS_PTRACE',IMAGE,'python3','-m','pytest','-o','addopts=-q -p no:cacheprovider'])
        run('end-to-end',[sys.executable,'-m','tests.e2e.acceptance','--out',str(OUT/'e2e'),'--image',IMAGE])
        run('runtime-scan',[sys.executable,'scripts/scan_runtime_logs.py',str(OUT/'e2e'/'work')])
        result['passed']=True
    finally:
        (OUT/'quality-gate.json').write_text(json.dumps(result,indent=2)+'\n')
    return 0
if __name__=='__main__': raise SystemExit(main())
