"""Prepare the writable tree actually consumed by Make."""
import os
from pathlib import Path
import shutil
import subprocess

EXCLUDED = shutil.ignore_patterns('.git', '.env', '.env.*', 'work', '__pycache__')


def source_files(root):
    """Walk build inputs without traversing Git's database or omitted inputs."""
    for directory, dirs, files in os.walk(root):
        excluded = EXCLUDED(directory, dirs + files)
        dirs[:] = [name for name in dirs if name not in excluded]
        for name in dirs + [name for name in files if name not in excluded]:
            yield Path(directory) / name


def prepare_project(fixture, project, timeout):
    """Clone repository metadata independently; overlay the exact input worktree.

    The overlay matters after a repair: HEAD still names the original revision
    but the Makefile being rechecked may already contain an uncommitted patch.
    """
    if not (fixture / '.git').exists():
        shutil.copytree(fixture, project, ignore=EXCLUDED)
        return {'kind': 'source-archive'}

    env = dict(os.environ, GIT_CONFIG_COUNT='2', GIT_CONFIG_KEY_0='safe.directory',
               GIT_CONFIG_VALUE_0=str(fixture), GIT_CONFIG_KEY_1='safe.directory',
               GIT_CONFIG_VALUE_1=str(fixture / '.git'), GIT_OPTIONAL_LOCKS='0')

    def git(cwd, *args, data=None, allowed=(0,)):
        proc = subprocess.run(['git', *args], cwd=cwd, env=env, input=data,
                              capture_output=True, timeout=timeout)
        if proc.returncode not in allowed:
            raise ValueError('Git workspace preparation failed: ' + proc.stderr.decode(errors='replace').strip())
        return proc.stdout

    head = git(fixture, 'rev-parse', '--verify', 'HEAD^{commit}').decode().strip()
    for raw in git(fixture, 'ls-files', '-z').split(b'\0'):
        path = Path(os.fsdecode(raw))
        if raw and EXCLUDED('', list(path.parts)) and (fixture / path).exists():
            raise ValueError('Tracked input conflicts with workspace exclusions: ' + str(path))
    git(fixture, 'clone', '--no-local', '--no-recurse-submodules', '--no-checkout',
        '--', str(fixture), str(project))
    git(project, 'update-ref', '--no-deref', 'HEAD', head)
    git(project, 'read-tree', head)
    staged = git(fixture, 'diff', '--cached', '--binary', '--full-index', '--no-ext-diff',
                 '--no-textconv', '--no-renames', head)
    if staged:
        git(project, 'apply', '--cached', '--whitespace=nowarn', '-', data=staged)
    shutil.copytree(fixture, project, ignore=EXCLUDED, dirs_exist_ok=True)
    git(project, 'update-index', '-q', '--refresh', allowed=(0, 1))
    actual = git(project, 'rev-parse', 'HEAD').decode().strip()
    if actual != head:
        raise ValueError('Prepared Git checkout has a different HEAD')
    return {'kind': 'git', 'head': head}
