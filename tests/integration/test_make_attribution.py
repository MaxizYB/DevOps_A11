"""Check the exact graph against file contents produced by GNU Make and shell."""
import json

from a11_devops.buildchecker.fullcheck import full_check


def test_one_recipe_independent_commands_and_direct_intermediate(tmp_path):
    project = tmp_path / 'project'
    project.mkdir()
    (project / 'a.in').write_text('left')
    (project / 'b.in').write_text('right')
    (project / 'Makefile').write_text(
        'all: result\nresult: a.out b.out\n\tcat a.out b.out > result\n'
        'a.out b.out &: a.in b.in\n\t(cat a.in > a.out) && (cat b.in > b.out)\n'
        'clean:\n\trm -f a.out b.out result\n')
    out = tmp_path / 'analysis'
    report = full_check(project, out, build_command='make -j2 all')
    assert report['status'] == 'SUCCEEDED', report
    assert (out / 'project/result').read_text() == 'leftright'
    graph = json.loads((out / 'actual-graph.json').read_text())
    assert {(e['target'], e['dependency']) for e in graph} == {
        ('a.out','a.in'), ('b.out','b.in'), ('result','a.out'), ('result','b.out')}
    for edge in graph:
        anchor = edge['evidence']
        lines = (out / 'trace' / anchor['trace_file']).read_text().splitlines()
        assert edge['dependency'] in lines[anchor['line'] - 1]
