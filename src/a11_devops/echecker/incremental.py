"""Paper-style incremental GNU Make analysis on a pinned, single-Make build."""
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import time
from graphlib import CycleError, TopologicalSorter

from a11_devops.buildchecker.fullcheck import (
    Unsupported, compare_dependencies, declaration_graph, execute, execution_graph, project_path,
)
from a11_devops.echecker.preprocessor import preprocessor_lines

FORMAT = 'make-incremental-1'
HEADERS = {'.h', '.hh', '.hpp', '.hxx', '.inc'}
SOURCES = {'.c', '.cc', '.cpp', '.cxx', '.C', '.S'}
# GNU Make 4.3 and 4.4 print different --trace prefixes for the same recipe.
RECIPE = re.compile(r"^(?:.+?:\d+|<builtin>): (?:update target |target )'([^']+)' (?:due to:|does not exist)")


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + '\n')


def git(project, *args):
    run = subprocess.run(['git', '-c', 'core.hooksPath=/dev/null', *args], cwd=project,
                         capture_output=True, timeout=90)
    if run.returncode:
        raise ValueError(f'Git {args[0]} failed: {os.fsdecode(run.stderr[-1500:])}')
    return run.stdout


def revision(project):
    return git(project, 'rev-parse', 'HEAD').decode().strip()


def changes(project, old, new):
    fields = git(project, 'diff', '--no-ext-diff', '--name-status', '-z', '-M', old, new).split(b'\0')[:-1]
    items = iter(map(os.fsdecode, fields))
    result = []
    for status in items:
        first = next(items)
        last = next(items) if status.startswith('R') else first
        result.append(dict(status=status[0], old=None if status == 'A' else first,
                           new=None if status == 'D' else last))
    return result


def directive_changes(project, old, new, files):
    result = []
    for item in files:
        if not any(Path(p).suffix in HEADERS | SOURCES for p in (item['old'], item['new']) if p):
            continue
        def directives(commit, path):
            if not path:
                return []
            return preprocessor_lines(git(project, 'show', commit + ':' + path).decode(errors='replace'))
        before = directives(old, item['old'])
        after = directives(new, item['new'])
        if before != after:
            result.append(dict(old=item['old'], new=item['new'], before=before, after=after))
    return result


def run(argv, project, output):
    if execute(argv, project, output, output.with_suffix('.stderr'), 120):
        raise ValueError(f'{argv[0]} failed; inspect {output.name} and {output.with_suffix(".stderr").name}')


def recipes(project, goals, folder):
    log = folder / 'commands.log'
    run(['make', '--no-print-directory', '-Bn', '--trace', '--', *goals], project, log)
    commands = {}
    current = None
    for line in log.read_text(errors='replace').splitlines():
        match = RECIPE.match(line)
        if match:
            current = match[1]
            commands[current] = []
        elif current and line.strip():
            commands[current].append(line.replace(str(project), '${PROJECT}'))
    if not commands:
        raise Unsupported('Cannot map expanded commands to Make targets')
    return commands


def tracked(project):
    return {os.fsdecode(p) for p in git(project, 'ls-files', '-z').split(b'\0') if p}


def database(project, goals, folder):
    path = folder / 'make-db.txt'
    run(['make', '--no-print-directory', '-np', '--', *goals], project, path)
    return declaration_graph(path, str(project))


def observe(project, args, folder, known, *, allow_empty=False):
    folder.mkdir()
    log = folder / 'make.log'
    traced = ['strace', '-ff', '-ttt', '-T', '-s', '4096', '-o', str(folder / 't'),
              '-e', 'trace=%file,%process,pipe,pipe2,socketpair', 'make',
              '--no-print-directory', '--trace', *args]
    run(traced, project, log)
    actual, processes = execution_graph(folder, str(project), known, allow_empty=allow_empty)
    scheduled = {m[1] for line in log.read_text(errors='replace').splitlines()
                 if (m := RECIPE.match(line))}
    if not actual and any((project / name).is_file() for name in scheduled):
        raise Unsupported('Make ran a file recipe but its output could not be observed')
    reads = next(p['make_reads'] for p in processes if 'make_reads' in p)
    return actual, reads


def compiler_inputs(project, commands, observed, folder):
    """Cross-check a simple compiler recipe in its actual macro/include configuration.

    In particular, a compiler producing both .d and .o can expose the headers
    under its dependency-file writer instead of the final assembler process.
    """
    probes = {}
    for name, item in observed.items():
        lines = commands.get(name, [])
        if len(lines) != 1:
            continue
        command = lines[0].replace('${PROJECT}', str(project))
        if any(char in command for char in ('$', '`', '|', '&', ';', '>', '<')):
            continue
        argv = shlex.split(command)
        if (not argv or Path(argv[0]).name not in {'cc', 'gcc', 'clang', 'c++', 'g++', 'clang++'}
                or '-c' not in argv):
            continue
        args = iter(argv[1:])
        flags = []
        for arg in args:
            if arg in ('-o', '-MF', '-MT', '-MQ'):
                next(args, None)
            elif arg not in ('-c', '-MD', '-MMD', '-MP') and not arg.startswith(('-MF', '-MT', '-MQ', '-o')):
                flags.append(arg)
        if not any(Path(arg).suffix in SOURCES for arg in flags):
            continue
        number = len(probes) + 1
        log = folder / f'compiler-{number}.log'
        run([argv[0], *flags, '-MM', '-MT', 'echecker-inputs'], project, log)
        rule = log.read_text(errors='replace').replace(chr(92) + chr(10), ' ')
        label, separator, inputs = rule.partition(':')
        if label.strip() != 'echecker-inputs' or not separator:
            raise Unsupported(f'Cannot resolve compiler dependencies for {name}')
        deps = sorted({p for raw in shlex.split(inputs)
                       if (p := project_path(raw, str(project), str(project)))})
        probes[name] = deps
        for dep in deps:
            item['dependencies'].setdefault(dep, dict(source='compiler', artifact=log.name))
    return probes


def stamp(actual, commit, stage, job):
    for item in actual.values():
        item['origin'] = dict(commit=commit, observation=stage, job=job)
    return actual


def verdict(project, goals, folder, active, make_reads):
    declared = database(project, goals, folder)
    makefiles = {part for line in (folder / 'make-db.txt').read_text(errors='replace').splitlines()
                 if line.startswith('MAKEFILE_LIST :=') for part in line.partition(':=')[2].split()}
    definitions = {name: evidence for name, evidence in make_reads.items() if name in makefiles}
    compared = compare_dependencies(active, declared, definitions)
    return ([r for r in compared if 'review_reason' not in r],
            [r for r in compared if 'review_reason' in r],
            {k: sorted(declared.get(k, {}).get('dependencies', {})) for k in active})


def identities(rows):
    return sorted([row['type'], row['target'], row['dependency']] for row in rows)


def clean_state(base, project, where, goals, context, job):
    where.mkdir()
    sha = revision(base)
    # A new Git checkout contains no untracked objects from another build.
    git(base, 'clone', '--no-local', '--no-checkout', '--', str(base), str(project))
    git(project, 'checkout', '--detach', sha)
    names = tracked(project)
    if any((project / name).is_symlink() for name in names):
        raise Unsupported('Tracked symlinks require symlink-aware file attribution')
    actual, reads = observe(project, ['-B', '--', *goals], where / 'full', names)
    commands = recipes(project, goals, where)
    compiler_inputs(project, commands, actual, where)
    actual = {name: item for name, item in actual.items() if name in commands}
    if not actual:
        raise Unsupported('Cannot attribute baseline outputs to requested Make recipes')
    findings, _, _ = verdict(project, goals, where, actual, reads)
    state = dict(format=FORMAT, commit=sha, context=context, commands=commands,
                 findings=identities(findings), actual=stamp(actual, sha, 'full', job))
    shutil.copytree(project, where / 'project', symlinks=True)
    save(where / 'state.json', state)
    return state


def refresh_plan(files, directives, previous, commands, natural):
    """Return why an unobserved output needs real execution in the new configuration."""
    changed = {p for row in files for p in (row['old'], row['new']) if p}
    edited_directives = {p for row in directives for p in (row['old'], row['new']) if p}
    # A new earlier include search candidate can shadow a previously observed file.
    header_set_changed = any(row['status'] in ('A', 'D', 'R') and any(
        p and Path(p).suffix in HEADERS for p in (row['old'], row['new'])) for row in files)
    reasons = {}
    for name in commands:
        if name in natural:
            continue
        item = previous['actual'].get(name)
        why = []
        if previous['commands'].get(name) != commands[name]:
            why.append('expanded command changed')
        if item:
            deps = set(item['dependencies'])
            if deps & edited_directives:
                why.append('preprocessor directives changed')
            if deps & changed:
                why.append('historical input changed')
            if header_set_changed and any(Path(p).suffix in SOURCES for p in deps):
                why.append('header search candidates changed')
            refreshed_inputs = sorted(deps.intersection(natural))
            why.extend('upstream output rebuilt: ' + p for p in refreshed_inputs)
        if why:
            reasons[name] = why
    return reasons


def rebuild(project, commands, historical, observed, make_reads, reasons, names, out, target_sha, job):
    # Include consumers linked by an observed but undeclared edge. Make's own
    # ordering cannot guarantee that these consumers see the refreshed output.
    edges = {name: set(item['dependencies']).intersection(commands)
             for name, item in (historical | observed).items() if name in commands}
    try:
        ordered = tuple(TopologicalSorter(edges).static_order())
        for name in ordered:
            upstream = sorted(edges.get(name, set()).intersection(reasons))
            if upstream:
                reasons.setdefault(name, []).extend('upstream output refreshed: ' + p for p in upstream)
    except CycleError as exc:
        raise Unsupported('Cycle between historical build outputs') from exc
    forced = {}
    for name in dict.fromkeys((*ordered, *reasons)):
        if name not in reasons:
            continue
        path = project / name
        if (name in names or not path.resolve().is_relative_to(project)
                or path.is_symlink() or not path.is_file()):
            raise Unsupported(f'Cannot safely invalidate generated target {name}')
        path.unlink()
        folder = out / f'rebuild-{len(forced) + 1}'
        updates, reads = observe(project, ['--', name], folder, names)
        if name not in updates:
            raise Unsupported(f'Forced Make did not produce {name}')
        observed.update(stamp(updates, target_sha, folder.name, job))
        make_reads.update(reads)
        forced[name] = reasons[name]
    return forced


def check(base, target, goals, out, context, *, history=None, job='local', workspace=None):
    """Use one build path throughout: generated files can embed the absolute cwd."""
    # Each container has a private /tmp. Direct library callers can choose an
    # equally stable path when running concurrent local commit chains.
    directory = workspace or out.parent / '.echecker-build'
    directory.mkdir(mode=0o700)
    try:
        project = directory / 'project'
        return advance(base, target, goals, out, dict(context, build_path=str(project)), history, job, project)
    finally:
        shutil.rmtree(directory)


def advance(base, target, goals, out, context, history, job, project):
    started = time.monotonic()
    out.mkdir(parents=True, exist_ok=True)
    base_sha, target_sha = revision(base), revision(target)
    previous = None
    if history and (history / 'state.json').is_file() and (history / 'project/.git').is_dir():
        candidate = json.loads((history / 'state.json').read_text())
        if (candidate['format'], candidate['context'], candidate['commit']) == (FORMAT, context, base_sha):
            if revision(history / 'project') == base_sha:
                previous = candidate
    hit = previous is not None
    if not hit:
        history = out / 'cold-state'
        previous = clean_state(base, project, history, goals, context, job)
    else:
        shutil.copytree(history / 'project', project, symlinks=True)
    baseline_ms = 0 if hit else round((time.monotonic() - started) * 1000)
    next_state = out / 'next-state'
    next_state.mkdir()
    git(project, 'fetch', '--no-tags', '--', str(target), target_sha)
    git(project, 'checkout', '--detach', target_sha)
    names = tracked(project)
    if any((project / name).is_symlink() for name in names):
        raise Unsupported('Tracked symlinks require symlink-aware file attribution')

    natural, make_reads = observe(project, ['--', *goals], out / 'natural', names, allow_empty=True)
    files = changes(project, base_sha, target_sha)
    directives = directive_changes(project, base_sha, target_sha, files)
    commands = recipes(project, goals, out)
    reasons = refresh_plan(files, directives, previous, commands, natural)
    observed = dict(stamp(natural, target_sha, 'natural', job))
    forced = rebuild(project, commands, previous['actual'], observed, make_reads, reasons,
                     names, out, target_sha, job)
    if forced and recipes(project, goals, out) != commands:
        raise Unsupported('Generated Make input changed the expanded plan during targeted rebuilds')
    probes = compiler_inputs(project, commands, observed, out)
    active = {name: item for name, item in previous['actual'].items() if name in commands}
    active.update(observed)
    # A side output such as a compiler depfile has no Make recipe of its own.
    # Preserve the observation separately; compare per Make output target.
    side_outputs = sorted(active.keys() - commands.keys())
    active = {k: v for k, v in active.items() if k in commands}
    if not active:
        raise Unsupported('No actual file output could be attributed to a requested Make recipe')
    findings, review, declared = verdict(project, goals, out, active, make_reads)
    current = identities(findings)
    previous_ids = set(map(tuple, previous['findings']))
    current_ids = set(map(tuple, current))
    state = dict(format=FORMAT, commit=target_sha, context=context, commands=commands,
                 actual=active, findings=current)
    shutil.copytree(project, next_state / 'project', symlinks=True)
    save(next_state / 'state.json', state)
    return dict(commit=target_sha, base_commit=base_sha, cache_hit=hit, baseline_ms=baseline_ms,
                elapsed_ms=round((time.monotonic() - started) * 1000),
                natural=sorted(natural), forced=forced, reused=sorted(active.keys() - observed.keys()),
                side_outputs=side_outputs, compiler_inputs=probes, changes=files, directives=directives,
                actual={k: sorted(v['dependencies']) for k, v in active.items()},
                origins={k: v['origin'] for k, v in active.items()}, declared=declared,
                findings=findings, review_candidates=review, added=sorted(current_ids - previous_ids),
                resolved=sorted(previous_ids - current_ids))
