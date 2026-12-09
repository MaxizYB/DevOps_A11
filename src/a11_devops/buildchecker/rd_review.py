"""Controlled incremental-vs-clean review of one explicit Make prerequisite."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
import time

from .fullcheck import execute
from .workspace import prepare_project, source_files


def remove_edge(content, target, dependency):
    """Edit a single literal ordinary prerequisite; reject unsupported Make syntax."""
    pattern = re.compile(rb'^' + re.escape(target.encode()) + rb':[ \t]+([^\r\n]*)$', re.M)
    matches = list(pattern.finditer(content))
    if len(matches) != 1:
        raise ValueError('Review requires one explicit target rule')
    row = matches[0]
    rhs = row[1]
    if not re.fullmatch(rb'[a-zA-Z0-9_./ \t-]+', rhs) or rhs.split().count(dependency.encode()) != 1:
        raise ValueError('Review requires one literal ordinary prerequisite on a simple rule')
    edited = b' '.join(word for word in rhs.split() if word != dependency.encode())
    return content[:row.start(1)] + edited + content[row.end(1):]


def review_rd(fixture, output, target, dependency, changed_input, makefile='Makefile', timeout=120):
    for name in (target, dependency, makefile):
        if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_./-]*', name) or '..' in Path(name).parts:
            raise ValueError('Review paths must be relative literal Make names')
    fixture, output = Path(fixture).resolve(), Path(output).resolve()
    if output == fixture or fixture in output.parents or output.exists():
        raise ValueError('Choose a new review directory outside the input tree')
    if any(path.is_symlink() for path in source_files(fixture)):
        raise ValueError('Review requires a symlink-free project tree')
    replacement = Path(changed_input).read_bytes()
    if replacement == (fixture / dependency).read_bytes():
        raise ValueError('The probe must change the dependency content')
    output.mkdir(parents=True)
    def digest(raw):
        return hashlib.sha256(raw).hexdigest()

    report = dict(target=target, dependency=dependency, makefile=makefile,
                  change_sha256=digest(replacement), arms={}, assessment='INCONCLUSIVE')
    # Both arms use the same absolute build path (including for debug information).
    with tempfile.TemporaryDirectory(dir=output) as temp:
        project = Path(temp) / 'project'
        for arm in ('declared', 'removed'):
            prepare_project(fixture, project, timeout)
            logs = output / arm
            logs.mkdir()

            def run(step, *goals):
                code = execute(['make', '-f', makefile, *goals], project, logs / (step+'.log'),
                               logs / (step+'.stderr.log'), timeout)
                if code:
                    raise ValueError(f'Make failed during {arm}/{step}, exit {code}')

            def built_hash():
                path = project / target
                if path.resolve() != path or not path.is_file():
                    raise ValueError('Review target must produce a regular project file')
                return digest(path.read_bytes())

            rule, changed = project / makefile, project / dependency
            if any(p.resolve() != p or not p.is_file() for p in (rule, changed)):
                raise ValueError('Review inputs must be regular project files')
            if arm == 'removed':
                rule.write_bytes(remove_edge(rule.read_bytes(), target, dependency))
            run('initial-clean', 'clean')
            run('initial-build', target)
            before = built_hash()
            modified = replacement
            if arm == 'removed' and makefile == dependency:
                modified = remove_edge(modified, target, dependency)
            changed.write_bytes(modified)
            # Ensure Make can observe the edit even on a coarse timestamp filesystem.
            deadline = time.monotonic() + 3
            while changed.stat().st_mtime_ns <= (project / target).stat().st_mtime_ns:
                if time.monotonic() >= deadline:
                    raise ValueError('Cannot establish an observable timestamp change')
                time.sleep(0.02)
                changed.touch()
            run('incremental-plan', '-n', target)
            run('incremental-build', target)
            increment = built_hash()
            run('reference-clean', 'clean')
            if (project / target).exists() or changed.read_bytes() != modified:
                raise ValueError('Clean must remove the target and preserve the input change')
            run('reference-build', target)
            report['arms'][arm] = dict(initial=before, incremental=increment, clean=built_hash())
            shutil.rmtree(project)
    keep, drop = report['arms']['declared'], report['arms']['removed']
    if (keep['initial'] == drop['initial'] and keep['clean'] == drop['clean']
            and keep['initial'] != keep['clean'] and keep['incremental'] == keep['clean']):
        if drop['incremental'] == drop['clean']:
            report['assessment'] = 'REDUNDANT_FOR_PROBE'
        elif drop['incremental'] == drop['initial']:
            report['assessment'] = 'REQUIRED_FOR_PROBE'
    (output / 'review.json').write_text(json.dumps(report, indent=2)+'\n')
    return report
