"""Real GNU Make/strace regression against the retained independent oracle."""
import shutil
from pathlib import Path
import pytest
from a11_devops.buildchecker.cli import main
from tests.support.component_gate import evaluate
import json

FIXTURE = Path(__file__).resolve().parents[1] / 'fixtures/md-rd'

@pytest.mark.parametrize('case', ['original-1', 'original-2', 'original-3', 'fixed', 'build-failed', 'unsupported', 'timeout'])
def test_component_gate(case, tmp_path):
    if not all(shutil.which(x) for x in ('strace','gcc','make')):
        pytest.fail('real detector regression requires Linux strace, GCC and Make')
    source=tmp_path/'fixture'; shutil.copytree(FIXTURE,source)
    makefile=source/'Makefile'
    if case=='fixed':
        makefile.write_text(makefile.read_text().replace('main.o: main.c unused.h','main.o: main.c config.h'))
    elif case=='build-failed':
        (source/'config.h').unlink()
    elif case=='unsupported':
        makefile.write_text('app: main.c\n\ttee one two < main.c > /dev/null\n.PHONY: clean\nclean:\n\trm -f one two\n')
    elif case=='timeout':
        makefile.write_text('app: main.c\n\tsleep 10\n\tcp main.c app\n.PHONY: clean\nclean:\n\trm -f app\n')
    out=tmp_path/'evidence'
    code=main(['full-check','--fixture',str(source),'--out',str(out),'--fail-on-findings','--timeout','1' if case=='timeout' else '30'])
    report=json.loads((out/'findings.json').read_text())
    evaluate(case,code,report)
    if report['status']=='SUCCEEDED':
        assert all((out/name).is_file() for name in ('actual-graph.json','declared-graph.json','processes.json','make-db.txt'))
        assert any((out/'trace').glob('t.*'))
