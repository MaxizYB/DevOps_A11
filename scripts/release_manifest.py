"""Prepare a local candidate from a verified, clean source and exact tested image."""
import argparse,hashlib,json,os,subprocess,uuid
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser();p.add_argument('--gate',type=Path,default=None);p.add_argument('--out',type=Path);a=p.parse_args()
    if a.gate is None:raise SystemExit('Specify --gate pointing to a successful work/.../quality-gate.json')
    gate=json.loads(a.gate.read_text());sha=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    if not gate.get('passed') or gate.get('source_commit')!=sha or subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,text=True).strip():raise SystemExit('Release requires passing gate on the clean current commit')
    tested=json.loads((a.gate.parent/'image.json').read_text())[0]
    image=tested['Id'];labels=tested['Config'].get('Labels') or {}
    if labels.get('org.opencontainers.image.revision')!=sha or 'A11_SOURCE_DIRTY=false' not in tested['Config']['Env']:raise SystemExit('Tested image does not identify a clean commit')
    out=(a.out or ROOT/'work'/('release-'+uuid.uuid4().hex)).resolve()
    if out.exists() or not out.is_relative_to(ROOT/'work'):raise SystemExit('Use a new work directory')
    out.mkdir(parents=True);archive=out/'source.tar.gz'
    with archive.open('wb') as f:
        subprocess.run(['git', 'archive', '--format=tar.gz', '--prefix=a11-platform/',
                        '--add-virtual-file=a11-platform/SOURCE_COMMIT:' + sha, sha], cwd=ROOT, stdout=f, check=True)
    (out/'release.json').write_text(json.dumps({'scope':'A11 standalone candidate, not joint course RC','commit':sha,'image_id':image,'source_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'gate_sha256':hashlib.sha256(a.gate.read_bytes()).hexdigest()},indent=2)+'\n');print(out)
if __name__=='__main__':main()
