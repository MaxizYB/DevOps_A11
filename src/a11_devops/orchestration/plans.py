"""Resolve ordered client plans and validate their producer/consumer contracts."""
import json
import os
from pathlib import Path
import re

from a11_devops.common.contracts import COMMIT_RE, data_path, validate_request
from a11_devops.draft.execution import image_id

PRESETS = json.loads(Path(__file__).with_name('workflows.json').read_text())
# Stage -> (required products, produced products). Full-check is the paired BC call.
PRODUCTS = {
    'draft': ((), ('environment',)),
    'baseline-check': (('environment',), ('baseline',)),
    'target-check': (('environment',), ('target-report',)),
    'full-check': (('environment',), ('baseline', 'target-report')),
    'incremental-check': (('baseline', 'target-report'), ('incremental',)),
    'repair': (('incremental',), ('patch',)),
    'recheck': (('patch',), ('rechecked',)),
}


def steps_for(request):
    if request.get('mode') == 'custom':
        return request['steps']
    return PRESETS[request.get('mode', 'e12')]


def validate_plan(request):
    if not isinstance(request, dict) or request.get('mode') != 'custom':
        validate_request(request)
        if request['mode'] != 'e12' or 'steps' in request:
            raise ValueError('Use mode=custom for an explicit step list')
        if request.get('build_timeout', 600) > 600:
            raise ValueError('build_timeout must be at most 600 seconds')
        return
    allowed = {'mode', 'steps', 'project_profile', 'repo', 'target', 'base', 'candidate',
               'broken_dockerfile', 'expected_output', 'build_timeout', 'make_targets'}
    if request.keys() - allowed:
        raise ValueError('Unknown workflow input fields')
    steps = request.get('steps')
    if not isinstance(steps, list) or not steps or any(
            not isinstance(s, str) or s not in PRODUCTS for s in steps):
        raise ValueError('steps must list known workflow stages')
    profile = request.get('project_profile', 'make')
    independent = profile == 'make' and 'incremental-check' in steps
    prepared = 'draft' not in steps
    available = {'environment'} if prepared else set()
    for step in steps:
        needs, produces = PRODUCTS[step]
        if independent and step == 'incremental-check':
            needs = ('environment',)
        missing = set(needs) - available
        if missing:
            raise ValueError(f'{step} requires earlier products: {sorted(missing)}')
        if available.intersection(produces):
            raise ValueError(f'{step} repeats a product in this workflow')
        available.update(produces)
    if profile not in ('make', 'teaching', 'cjson'):
        raise ValueError('Unknown project_profile')
    if profile == 'make' and any(s not in ('baseline-check', 'target-check', 'full-check', 'incremental-check') for s in steps):
        raise ValueError('Unsupported stage for the make profile')
    if not data_path(request.get('repo'), 'repo').is_dir():
        raise ValueError('Repository does not exist')
    for field in ['target'] + (['base'] if independent or 'baseline' in available or 'base' in request else []):
        if not isinstance(request.get(field), str) or not COMMIT_RE.fullmatch(request[field]):
            raise ValueError(f'{field} requires a full commit SHA')
    targets = request.get('make_targets', [])
    if ('make_targets' in request and profile != 'make' or not isinstance(targets, list)
            or len(targets) > 16 or any(not isinstance(t, str) or not re.fullmatch(
                r'[a-zA-Z0-9_][a-zA-Z0-9_./-]{0,127}', t) or '..' in t.split('/') for t in targets)):
        raise ValueError('make_targets accepts relative Make goal names for the make profile')
    if prepared:
        if any(k in request for k in ('candidate','broken_dockerfile','expected_output','build_timeout')):
            raise ValueError('DRAFT inputs require the draft stage')
        image_id(os.environ.get('A11_PREPARED_IMAGE_ID'))
    else:
        if not data_path(request.get('candidate'), 'candidate').is_file():
            raise ValueError('candidate file required for draft')
        if profile == 'cjson' and not data_path(request.get('broken_dockerfile'), 'broken_dockerfile').is_file():
            raise ValueError('broken_dockerfile required for cjson draft')
        if profile != 'cjson' and 'broken_dockerfile' in request:
            raise ValueError('broken_dockerfile requires cjson')
        timeout = request.get('build_timeout', 600)
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout <= 600:
            raise ValueError('build_timeout must be in (0, 600]')
        if not isinstance(request.get('expected_output', '1'), str) or not request.get('expected_output','1'):
            raise ValueError('expected_output must be a nonempty string')
