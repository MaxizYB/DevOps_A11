"""Run inside the API container, with the installed client and a fresh Git fixture."""
import json
import uuid

from a11_devops.common.paths import ROOT
from a11_devops.common.process import commit
from a11_devops.dev.fixtures import fixture
from a11_devops.echecker.incremental import revision
from a11_devops.gateway.client import collect


key = 'smoke-' + uuid.uuid4().hex
project = ROOT / 'data' / key / 'repo'
fixture(project)
base = revision(project)
source = project / 'main.c'
source.write_text('#include "extra.h"\n' + source.read_text())
target = commit(project, 'Read an additional undeclared header')
out = ROOT / 'work' / key
request = dict(mode='custom', project_profile='make', steps=['target-check', 'incremental-check'],
               repo=str(project), base=base, target=target, make_targets=['main.o'])
state = collect('http://127.0.0.1:8080', request, key, out, 300)
downloads = out / 'downloads'
for report in ('target-full/findings.json', 'incremental-report.json'):
    data = json.loads((downloads / report).read_text())
    findings = data.get('data', data)['findings']
    edges = {(row['type'], row['target'], row['dependency']) for row in findings}
    if ('MISSING', 'main.o', 'extra.h') not in edges:
        raise ValueError(f'{report} did not detect the added header')
print(json.dumps(dict(job_id=state['job_id'], status=state['status'], evidence='work/' + key,
                      verified='BuildChecker + EChecker: main.o -> extra.h')))
