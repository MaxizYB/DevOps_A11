"""Job artifacts, content identity, and atomic JSON writes."""
import hashlib,json
from pathlib import Path
from a11_devops.common.paths import ROOT

def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    temporary.replace(path)

def artifact(path, out, job_id):
    relative = path.relative_to(out).as_posix()
    if 'actual-graph' in relative:
        kind = 'ACTUAL_GRAPH'
    elif 'declared-graph' in relative:
        kind = 'DECLARED_GRAPH'
    elif relative.endswith('.patch'):
        kind = 'PATCH'
    elif relative.endswith('.log') or '/trace/' in relative:
        kind = 'BUILD_LOG'
    elif relative.endswith('.json'):
        kind = 'ERROR_REPORT'
    else:
        kind = 'TEST_RESULT'
    media_type = 'application/json' if relative.endswith('.json') else (
        'text/x-diff' if relative.endswith('.patch') else 'text/plain'
    )
    data = path.read_bytes()
    return {
        'artifact_id': relative,
        'type': kind,
        'uri': f'artifact://{job_id}/{relative}',
        'media_type': media_type,
        'producer_job_id': job_id,
        'sha256': hashlib.sha256(data).hexdigest(),
        'bytes': len(data),
    }


def configuration_id():
    """Fingerprint the locked container environment without leaking local paths."""
    lock = Path('/opt/toolchain.lock')
    if lock.is_file():
        material = lock.read_bytes()
    else:
        paths = [
            ROOT / 'deploy/images/toolchain.Dockerfile',
            ROOT / 'requirements-dev.lock',
        ]
        material = b''.join(
            path.relative_to(ROOT).as_posix().encode() + b'\0' + path.read_bytes() + b'\0'
            for path in paths if path.is_file()
        )
    return 'cfg-e11e12-' + hashlib.sha256(material).hexdigest()[:16]
