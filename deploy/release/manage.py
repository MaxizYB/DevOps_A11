"""Manage a versioned A11 installation using Docker and the Python standard library."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
COMPOSE = ['docker', 'compose', '--profile', 'monitoring']
ROLES = ('api', 'buildchecker', 'draft', 'echecker', 'mdfixer')


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def inspect_image(ref):
    return json.loads(output('docker', 'image', 'inspect', ref))[0]


def check_image(image, release):
    # Docker's local ID can denote a config or a manifest, depending on its store.
    labels = image['Config'].get('Labels') or {}
    if (labels.get('org.opencontainers.image.revision') != release['commit']
            or image['RootFS']['Layers'] != release['layers']
            or image['Architecture'] != 'amd64' or image['Os'] != 'linux'):
        raise SystemExit('Image differs from the tested linux/amd64 release')


def import_archive(release, archive):
    digest = hashlib.sha256()
    with archive.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    if digest.hexdigest() != release['archive_sha256']:
        raise SystemExit('Image archive SHA-256 mismatch')
    subprocess.run(['docker', 'load', '-i', str(archive)], check=True)
    return release['archive_tag']


def acquire_image(release):
    archive = ROOT / release['archive']
    if archive.is_file():
        return import_archive(release, archive)
    ref = release['image']
    if subprocess.run(['docker', 'image', 'inspect', ref],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
        return ref
    if subprocess.run(['docker', 'pull', ref]).returncode == 0:
        return ref
    if os.environ.get('A11_REQUIRE_REGISTRY') == '1':
        raise SystemExit('Registry pull failed')
    print('Using the verified GitHub Release image archive instead.', flush=True)
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        download = Path(tmp) / archive.name
        subprocess.run(['curl', '-fL', '--retry', '2', '--connect-timeout', '15',
                        '-o', str(download), release['archive_url']], check=True)
        return import_archive(release, download)


def configure():
    config = ROOT / '.env'
    if not config.exists():
        settings = (ROOT / '.env.example').read_text().replace(
            'GRAFANA_ADMIN_PASSWORD=\n', 'GRAFANA_ADMIN_PASSWORD=' + secrets.token_hex(24) + '\n')
        with open(config, 'x', opener=lambda path, flags: os.open(path, flags, 0o600)) as stream:
            stream.write(settings.rstrip() + '\n')
            stream.write('COMPOSE_PROJECT_NAME=a11-' + secrets.token_hex(5) + '\n')
    if config.stat().st_mode & 0o077:
        raise SystemExit('Run chmod 600 .env before continuing')
    for directory in ('work', 'data'):
        (ROOT / directory).mkdir(exist_ok=True)


def activate(ref, image_id):
    os.environ.update(A11_IMAGE=ref, A11_ROOT_DIR=str(ROOT), A11_PREPARED_IMAGE_ID=image_id)


def install(release):
    configure()
    ref = acquire_image(release)
    image = inspect_image(ref)
    check_image(image, release)
    activate(ref, image['Id'])
    config = json.loads(output(*COMPOSE, 'config', '--format', 'json'))
    for name in ('prometheus', 'grafana'):
        monitor = config['services'][name]['image']
        if subprocess.run(['docker', 'image', 'inspect', monitor],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
            subprocess.run(['docker', 'pull', monitor], check=True)
    state = dict(image=ref, image_id=image['Id'], version=release['version'])
    with tempfile.NamedTemporaryFile(mode='w', dir=ROOT, delete=False) as stream:
        json.dump(state, stream)
    os.replace(stream.name, '.installed.json')
    print('Installed', release['version'], image['Id'])


def smoke(release, image_id):
    for role in ROLES:
        container = output(*COMPOSE, 'ps', '-q', role)
        if output('docker', 'inspect', '--format', '{{.Image}}', container) != image_id:
            raise SystemExit('Wrong running image for ' + role)
    address = output(*COMPOSE, 'port', 'api', '8080')
    with urlopen('http://' + address + '/health', timeout=5) as response:
        if json.load(response)['deployment']['source_commit'] != release['commit']:
            raise SystemExit('Gateway revision mismatch')
    with (ROOT / 'smoke.py').open() as script:
        subprocess.run([*COMPOSE, 'exec', '-T', 'api', 'python3', '-'], stdin=script, check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['install', 'up', 'status', 'logs', 'down', 'smoke'])
    action = parser.parse_args().action
    os.chdir(ROOT)
    release = json.loads((ROOT / 'release.json').read_text())
    if action == 'install':
        install(release)
        return
    if not Path('.installed.json').is_file():
        raise SystemExit('Run make install first')
    state = json.loads(Path('.installed.json').read_text())
    activate(state['image'], state['image_id'])
    if action in ('up', 'smoke'):
        image = inspect_image(state['image'])
        check_image(image, release)
        if image['Id'] != state['image_id'] or release['version'] != state['version']:
            raise SystemExit('Image or version changed. Run make install again')
    if action == 'smoke':
        smoke(release, state['image_id'])
        return
    commands = {'up': ['up', '-d', '--wait', '--wait-timeout', '150'],
                'down': ['down'], 'status': ['ps'], 'logs': ['logs', '--timestamps', '--tail', '150']}
    subprocess.run([*COMPOSE, *commands[action]], check=True)


if __name__ == '__main__':
    main()
