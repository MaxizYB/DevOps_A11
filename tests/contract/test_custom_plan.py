import pytest

from a11_devops.orchestration import plans


def test_plan_preserves_order_and_requires_actual_producers(monkeypatch, tmp_path):
    monkeypatch.setattr(plans, 'data_path', lambda value, field: tmp_path)
    monkeypatch.setenv('A11_PREPARED_IMAGE_ID', 'sha256:' + 'a'*64)
    req = dict(mode='custom', project_profile='teaching', repo='repo', base='a'*40, target='b'*40,
               steps=['target-check', 'baseline-check', 'incremental-check'])
    plans.validate_plan(req)
    assert plans.steps_for(req) == req['steps']
    for steps in (['incremental-check'], ['repair'], ['target-check', 'full-check'], [], ['shell']):
        with pytest.raises(ValueError):
            plans.validate_plan(dict(req, steps=steps))
    minimal = dict(mode='custom', repo='repo', target='a'*40, steps=['target-check'])
    plans.validate_plan(minimal)
    for extra in (dict(make_targets=['-f']), dict(make_targets=['../x']), dict(image_id='tag'),
                  dict(steps=['draft']), dict(steps=['baseline-check'])):
        with pytest.raises(ValueError):
            plans.validate_plan(dict(minimal, **extra))


def test_independent_make_requires_base_but_no_bc_artifacts(monkeypatch, tmp_path):
    monkeypatch.setattr(plans, 'data_path', lambda value, field: tmp_path)
    monkeypatch.setenv('A11_PREPARED_IMAGE_ID', 'sha256:' + 'a'*64)
    req = dict(mode='custom', repo='repo', target='b'*40, steps=['incremental-check'])
    with pytest.raises(ValueError, match='base'):
        plans.validate_plan(req)
    plans.validate_plan(dict(req, base='a'*40))
