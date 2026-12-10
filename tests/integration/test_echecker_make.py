"""Known dependency edges, real GNU Make, and real parent/child Git revisions."""
import shutil
import subprocess

import pytest

from a11_devops.echecker.incremental import check, revision


@pytest.fixture
def versions(tmp_path):
    project = tmp_path / 'repo'
    project.mkdir()
    def git(*args):
        subprocess.run(['git', *args], cwd=project, check=True, capture_output=True)
    git('init', '-q')
    git('config', 'user.email', 'tests@example.invalid')
    git('config', 'user.name', 'tests')
    (project / 'main.c').write_text('#include "cfg.h"\nint x = VALUE;\n')
    (project / 'cfg.h').write_text('#include "a.h"\n')
    (project / 'a.h').write_text('#define VALUE 1\n')
    (project / 'b.h').write_text('#define VALUE 2\n')
    (project / 'Makefile').write_text('CFLAGS = -O0\napp: main.o\n\tcp $< $@\n')
    def commit(name):
        git('add', '-A')
        git('commit', '-qm', name)
        snapshot = tmp_path / name
        shutil.copytree(project, snapshot)
        return snapshot
    return project, commit


def test_missing_header_rename_delete_and_reuse(tmp_path, versions):
    repo, commit = versions
    a = commit('a')
    (repo / 'cfg.h').write_text('#include "b.h"\n')
    b = commit('b')
    cold = tmp_path / 'ab'
    result = check(a, b, ['app'], cold, {'goals': ['app']})
    assert result['natural'] == []
    assert set(result['forced']) == {'main.o', 'app'}
    assert result['actual']['main.o'] == ['b.h', 'cfg.h', 'main.c']
    assert {(r['target'], r['dependency']) for r in result['findings']} == {
        ('main.o', 'cfg.h'), ('main.o', 'b.h')}
    assert result['directives'][0]['old'] == 'cfg.h'
    assert not result['cache_hit']
    (repo / 'b.h').rename(repo / 'new.h')
    (repo / 'a.h').unlink()
    (repo / 'cfg.h').write_text('#include "new.h"\n')
    c = commit('c')
    warm = tmp_path / 'bc'
    result = check(b, c, ['app'], warm, {'goals': ['app']}, history=cold/'next-state')
    assert result['cache_hit'] and result['baseline_ms'] == 0
    assert ('R', 'b.h', 'new.h') in [(c['status'], c['old'], c['new']) for c in result['changes']]
    assert result['actual']['main.o'] == ['cfg.h', 'main.c', 'new.h']
    same = check(c, c, ['app'], tmp_path/'cc', {'goals': ['app']}, history=warm/'next-state')
    assert same['cache_hit'] and same['natural'] == [] and same['forced'] == {}
    assert same['reused'] == ['app', 'main.o'] and same['commit'] == revision(c)


def test_recipe_change_and_cache_configuration_mismatch(tmp_path, versions):
    repo, commit = versions
    a = commit('first')
    makefile = repo / 'Makefile'
    makefile.write_text(makefile.read_text().replace('-O0', '-O2 -DOTHER=1'))
    b = commit('second')
    out = tmp_path / 'one'
    result = check(a, b, ['app'], out, {'image': 'one'})
    assert result['natural'] == []
    assert 'expanded command changed' in result['forced']['main.o']
    (repo/'main.c').write_text((repo/'main.c').read_text().replace('int x', 'long x'))
    c = commit('third')
    current = check(b, c, ['app'], tmp_path/'two', {'image': 'two'}, history=out/'next-state')
    assert not current['cache_hit']
    assert current['natural'] == ['app', 'main.o']
    assert current['directives'] == [] and current['actual'] == result['actual']


def test_removed_target_and_new_source_do_not_leave_stale_history(tmp_path, versions):
    repo, commit = versions
    makefile = repo / 'Makefile'
    makefile.write_text('all: main.o old.o\n')
    (repo / 'old.c').write_text('int old;\n')
    a = commit('old')
    (repo / 'old.c').unlink()
    (repo / 'new.c').write_text('#include "cfg.h"\nint value = VALUE;\n')
    makefile.write_text('all: main.o new.o\n')
    b = commit('new')
    result = check(a, b, ['all'], tmp_path/'added', {})
    assert set(result['actual']) == {'main.o', 'new.o'}
    assert result['natural'] == ['new.o'] and result['reused'] == ['main.o']
    assert set(map(tuple, result['added'])) == {
        ('MISSING', 'new.o', 'cfg.h'), ('MISSING', 'new.o', 'a.h')}


def test_failed_target_leaves_no_publishable_state(tmp_path, versions):
    repo, commit = versions
    a = commit('good')
    (repo/'main.c').write_text('#error broken target checkout\n')
    b = commit('bad')
    out = tmp_path/'failed'
    with pytest.raises(ValueError, match='failed'):
        check(a, b, ['app'], out, {})
    assert not (out/'next-state/state.json').exists()
    assert (out/'natural/make.stderr').is_file()


def test_generated_absolute_paths_survive_a_warm_checkout(tmp_path, versions):
    repo, commit = versions
    (repo/'Makefile').write_text(
        'out: source-path input\n\tcat "$$(cat source-path)" > out\n'
        'source-path: Makefile\n\tprintf "%s/input\\n" "$(CURDIR)" > source-path\n')
    (repo/'input').write_text('first')
    a = commit('one')
    (repo/'input').write_text('second')
    b = commit('two')
    first = tmp_path/'first-run'
    check(a, a, ['out'], first, {})
    second = tmp_path/'second-run'
    r = check(a, b, ['out'], second, {}, history=first/'next-state')
    assert r['cache_hit']
    assert (second/'next-state/project/out').read_text() == 'second'
    assert r['actual']['out'] == ['input', 'source-path']
