"""Identity of the installed platform source (not the analyzed project commit)."""
import hashlib,os,subprocess
from a11_devops.common.paths import ROOT,SOURCE_ROOT
B11_SOURCE = '7b45b9c04686f3aefe861bb1d8a17aa63c969f23'

def metadata():
    digest=hashlib.sha256()
    files=sorted([*SOURCE_ROOT.rglob('*.py'), SOURCE_ROOT/'orchestration/workflows.json'])
    for path in files:
        digest.update(path.relative_to(SOURCE_ROOT).as_posix().encode()+b'\0'+path.read_bytes()+b'\0')
    commit=os.environ.get('A11_SOURCE_COMMIT')
    dirty=(os.environ.get("A11_SOURCE_DIRTY") == "true") if "A11_SOURCE_DIRTY" in os.environ else None
    if not commit:
        try:
            commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True,stderr=subprocess.DEVNULL).strip()
            dirty=bool(subprocess.check_output(['git','status','--porcelain','--','src'],cwd=ROOT,text=True,stderr=subprocess.DEVNULL).strip())
        except (OSError,subprocess.CalledProcessError):
            pass
    return {'source_commit':commit,'implementation_sha256':digest.hexdigest(),'implementation_differs_from_commit':dirty,'b11_source_commit':B11_SOURCE,'scope':'Installed A11 platform source bytes; not analyzed project'}
