"""Assemble the public assets for the exact image that passed the candidate gate."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[1]


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def package(candidate, gate, version, image_ref, output):
    if not re.fullmatch(r'v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)', version):
        raise ValueError('Expected a stable vMAJOR.MINOR.PATCH tag')
    if not re.fullmatch(r'ghcr\.io/[a-z0-9_.-]+/a11-platform@sha256:[a-f0-9]{64}', image_ref):
        raise ValueError('Use a digest-pinned GHCR reference')
    release = json.loads((candidate / 'release.json').read_text())
    if (sha256(candidate / 'source.tar.gz') != release['source_sha256']
            or sha256(gate) != release['gate_sha256']):
        raise ValueError('Candidate evidence changed')
    tested = json.loads((gate.parent / 'image.json').read_text())[0]
    if tested['Id'] != release['image_id']:
        raise ValueError('Tested image mismatch')
    output.mkdir(parents=True, exist_ok=False)
    stem = 'a11-platform-' + version
    archive = output / (stem + '-linux-amd64.tar.gz')
    tag = 'a11-platform:' + version + '-' + release['commit'][:12]
    subprocess.run(['docker', 'tag', tested['Id'], tag], check=True)
    with archive.open('wb') as stream:
        with subprocess.Popen(['docker', 'save', tag], stdout=subprocess.PIPE) as export:
            subprocess.run(['gzip', '-1'], stdin=export.stdout, stdout=stream, check=True)
        if export.returncode:
            raise RuntimeError('docker save failed')
    release.update(version=version, image=image_ref, layers=tested['RootFS']['Layers'],
                   archive=archive.name, archive_tag=tag, archive_sha256=sha256(archive),
                   archive_url=f'https://github.com/MaxizYB/DevOps_A11/releases/download/{version}/{archive.name}')
    manifest = output / 'release.json'
    manifest.write_text(json.dumps(release, indent=2) + '\n')
    shutil.copyfile(candidate / 'source.tar.gz', output / 'source.tar.gz')
    shutil.copyfile(gate, output / 'quality-gate.json')
    with tarfile.open(output / (stem + '.tar.gz'), 'w:gz') as bundle:
        for name in ('Makefile', 'manage.py', 'smoke.py', 'README.md'):
            bundle.add(ROOT / 'deploy/release' / name, arcname=stem + '/' + name)
        bundle.add(ROOT / 'deploy/compose.yaml', arcname=stem + '/compose.yaml')
        bundle.add(ROOT / 'deploy/monitoring', arcname=stem + '/monitoring')
        bundle.add(ROOT / '.env.example', arcname=stem + '/.env.example')
        bundle.add(manifest, arcname=stem + '/release.json')
    checks = [f'{sha256(p)}  {p.name}\n' for p in sorted(output.iterdir())]
    (output / 'SHA256SUMS').write_text(''.join(checks))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('version')
    parser.add_argument('image_ref')
    args = parser.parse_args()
    package(ROOT / 'work/candidate', ROOT / 'work/ci/quality-gate.json',
            args.version, args.image_ref, ROOT / 'work/release')
