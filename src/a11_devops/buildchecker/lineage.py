"""Project file identity across a producing process and a later rename."""
from collections import defaultdict


def fold_renames(targets, declared_paths, mutations):
    """Inline only a unique, consumed temporary generation. Preserve Make nodes.

    A second writer, unlink/recreate, multiple consumers or an unordered trace
    does not establish a unique publication. Return diagnostics for the caller.
    """
    consumers = defaultdict(set)
    for target, item in targets.items():
        for path in item['dependencies']:
            consumers[path].add(target)

    pending = {}
    for target, item in targets.items():
        move = item['output_evidence']
        source = move.get('rename_from')
        if source not in targets or source not in item['dependencies'] or source in declared_paths:
            continue
        if consumers[source] != {target}:
            continue
        producer = targets[source]['output_evidence']
        changes = mutations[source]
        if (len(changes) != 2 or producer not in changes or move not in changes
                or 'time_us' not in producer or 'time_us' not in move
                or producer['time_us'] >= move['time_us']):
            raise ValueError(f'Ambiguous file generation at rename of {source} to {target}')
        pending[target] = source

    def inherit(target):
        source = pending.pop(target, None)
        if source is None:
            return
        inherit(source)
        parent = targets.pop(source)
        child = targets[target]
        del child['dependencies'][source]
        move = child['output_evidence']
        for path, read in parent['dependencies'].items():
            evidence = dict(read, via_renames=[*read.get('via_renames', []), move])
            child['dependencies'].setdefault(path, evidence)
        child['metadata'].update(parent['metadata'])
        child['publications'] = [*parent.get('publications', []), move]
        child['processes'] = sorted(set(child['processes'] + parent['processes']))

    for target in list(pending):
        inherit(target)
