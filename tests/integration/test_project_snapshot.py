"""Snapshot a trusted, registered project without persisting Git trust settings."""
import subprocess

from a11_devops.dev.fixtures import fixture
from a11_devops.orchestration.pipeline import snapshot


def test_snapshot_keeps_commit_and_source(tmp_path):
    repo = tmp_path / 'source'
    fixture(repo)
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip()
    before = subprocess.check_output(['git', 'config', '--local', '--list'], cwd=repo)
    dest = tmp_path / 'snapshot'
    assert snapshot(repo, revision, dest, tmp_path / 'logs') == revision
    assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=dest).decode().strip() == revision
    assert (dest / 'main.c').read_bytes() == (repo / 'main.c').read_bytes()
    assert subprocess.check_output(['git', 'config', '--local', '--list'], cwd=repo) == before
