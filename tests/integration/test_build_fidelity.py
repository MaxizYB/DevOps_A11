import json
import subprocess


from a11_devops.buildchecker.fullcheck import full_check
from a11_devops.buildchecker.rd_review import review_rd
from a11_devops.buildchecker.workspace import prepare_project


def git(repo, *args):
    return subprocess.check_output(['git', *args], cwd=repo, text=True).strip()


def test_linked_worktree_preserves_tag_staging_and_dirty_overlay(tmp_path):
    repo = tmp_path/'repo'
    repo.mkdir()
    git(repo, 'init', '-q')
    git(repo, 'config', 'user.email', 'test@example.org')
    git(repo, 'config', 'user.name', 'Test')
    (repo/'input').write_text('committed')
    git(repo, 'add', 'input')
    git(repo, 'commit', '-qm', 'initial')
    git(repo, 'tag', '-am', 'release', 'v1')
    wt = tmp_path/'linked'
    git(repo, 'worktree', 'add', '--detach', str(wt))
    clean = tmp_path/'clean'
    assert prepare_project(wt, clean, 20)['head'] == git(repo, 'rev-parse', 'HEAD')
    assert git(clean, 'describe', '--dirty') == 'v1'
    (wt/'input').write_text('staged')
    git(wt, 'add', 'input')
    (wt/'input').write_text('unstaged')
    out = tmp_path/'dirty'
    prepare_project(wt, out, 20)
    assert git(out, 'describe', '--dirty') == 'v1-dirty'
    assert git(out, 'show', ':input') == 'staged'
    assert (out/'input').read_text() == (wt/'input').read_text() == 'unstaged'
    assert (out/'.git').is_dir()


def test_atomic_rename_retains_missing_input_and_real_intermediate(tmp_path):
    repo = tmp_path/'src'
    repo.mkdir()
    for name in ('used','omitted'):
        (repo/name).write_text(name)
    (repo/'Makefile').write_text('app: obj\n\tcat obj > app\n'
        'obj: used\n\tcat used omitted > stage\n\tmv stage pending\n\tmv pending obj\n'
        'clean:\n\trm -f app obj stage pending\n')
    out = tmp_path/'capture'
    report = full_check(repo, out)
    assert report['workspace'] == {'kind':'source-archive'}
    assert report['observed_targets'] == ['app','obj']
    assert [(f['type'], f['target'], f['dependency']) for f in report['findings']] == [('MISSING','obj','omitted')]
    graph = json.loads((out/'actual-graph.json').read_text())
    assert {(e['target'],e['dependency']) for e in graph} == {('obj','used'),('obj','omitted'),('app','obj')}
    via = report['findings'][0]['evidence'][0]['via_renames']
    assert [move['rename_to'] for move in via] == ['pending','obj']


def test_configuration_candidate_and_true_transitive_rd(tmp_path):
    repo = tmp_path/'src'
    repo.mkdir()
    (repo/'config.mk').write_text('VALUE=one\n')
    (repo/'data').write_text('A')
    (repo/'Makefile').write_text('include config.mk\napp: obj data\n\tcat obj > app\n'
        'obj: data config.mk\n\t(cat data && echo $(VALUE)) > obj\nclean:\n\trm -f app obj\n')
    r = full_check(repo,tmp_path/'analysis')
    assert [(f['target'], f['dependency'], f['review_reason']) for f in r['review_candidates']] == [
        ('obj','config.mk','BUILD_DEFINITION')]
    assert [(f['target'],f['dependency'],f['assessment']) for f in r['findings']] == [('app','data','CANDIDATE')]
    probe = tmp_path/'probe'
    probe.write_text('VALUE=two\n')
    assert review_rd(repo,tmp_path/'needed','obj','config.mk',probe)['assessment'] == 'REQUIRED_FOR_PROBE'
    probe.write_text('B')
    assert review_rd(repo,tmp_path/'extra','app','data',probe)['assessment'] == 'REDUNDANT_FOR_PROBE'


def test_reused_temporary_generation_is_not_silently_joined(tmp_path):
    repo = tmp_path/'src'
    repo.mkdir()
    (repo/'in').write_text('hello')
    (repo/'Makefile').write_text('app: in\n\tcat in > tmp\n\tmv tmp app\n'
        '\tcat in > tmp\n\trm tmp\nclean:\n\trm -f app tmp\n')
    result = full_check(repo, tmp_path/'out')
    assert result['error_code'] == 'UNSUPPORTED' and 'tmp' in result['error']


def test_declared_rename_source_remains_a_direct_make_target(tmp_path):
    project = tmp_path/'src'
    project.mkdir()
    (project/'input').write_text('value')
    (project/'Makefile').write_text('app: intermediate\n\tmv intermediate app\n'
        'intermediate: input\n\tcat input > intermediate\nclean:\n\trm -f intermediate app\n')
    out = tmp_path/'out'
    report = full_check(project, out)
    assert report['findings'] == [] and report['observed_targets'] == ['app', 'intermediate']
    graph = json.loads((out/'actual-graph.json').read_text())
    assert {(x['target'], x['dependency']) for x in graph} == {('app','intermediate'),('intermediate','input')}


def test_tracked_exclusion_cannot_silently_change_clean_checkout(tmp_path):
    project = tmp_path/'repo'
    project.mkdir()
    git(project, 'init', '-q')
    (project/'.env').write_text('fixture')
    git(project, 'add', '.env')
    git(project, '-c', 'user.name=Test', '-c', 'user.email=test@example.org', 'commit', '-qm', 'track')
    result = full_check(project, tmp_path/'out')
    assert result['status'] == 'FAILED' and 'Tracked input conflicts' in result['error']
