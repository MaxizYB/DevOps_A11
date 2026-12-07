"""Retained six-case incremental/full scan benchmark, independent of the deployment."""
import csv,json,uuid
from pathlib import Path
from a11_devops.dev.fixtures import fixture,commit
from a11_devops.echecker.teaching import scan
from a11_devops.buildchecker.fullcheck import full_check
from a11_devops.common.artifacts import save
from tests.support.validation import (CASES,compare_reports,expected_case,matrix_gate,measure_case,performance_summary,project_buildchecker,write_csv)

def main():
    out=Path('work')/('benchmark-'+uuid.uuid4().hex);out.mkdir(parents=True);p=out/'project';fixture(p)
    previous=scan(p);save(out/'baseline.json',previous);rows=[]
    for case in CASES:
        if case=='body':(p/'helper.c').write_text('int helper(void){return 0+0;}\n')
        if case=='include':(p/'main.c').write_text('#include "extra.h"\n'+(p/'main.c').read_text())
        if case=='declaration':(p/'Makefile').write_text((p/'Makefile').read_text().replace('main.c unused.h','main.c unused.h config.h extra.h'))
        if case=='flags':(p/'Makefile').write_text((p/'Makefile').read_text().replace('-O0','-O1'))
        if case=='header':(p/'config.h').write_text('#include "extra.h"\n#define VALUE 1\n')
        if case!='unchanged':commit(p,case)
        pair,previous=measure_case(p,out,case,previous,scan);rows.extend(pair)
    report=full_check(p,out/'final-buildchecker');assert report['status']=='SUCCEEDED',report
    comparison=compare_reports(previous,project_buildchecker(out/'final-buildchecker'),expected_case('header'))
    write_csv(out/'results.csv',rows);write_csv(out/'performance-summary.csv',performance_summary(rows));gate=matrix_gate(rows,out,comparison);save(out/'gate.json',gate)
    print(out,gate['passed']);return 0 if gate['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
