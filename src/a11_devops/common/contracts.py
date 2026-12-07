"""Validated request and stage envelope semantics."""
import hashlib,json,math,re
from pathlib import Path
from a11_devops.common.paths import ROOT

COMMIT_RE = re.compile(r'^[0-9a-fA-F]{40}$')
MODES = {'e11-a', 'e11-b', 'e12'}
PROFILES = {'teaching', 'cjson'}

class Failure(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)

def data_path(value, field):
    if not isinstance(value, str) or not value:
        raise Failure('INVALID_REQUEST', f'{field} must be a non-empty path')
    data_root = ROOT / 'data'
    if data_root.is_symlink():
        raise Failure('INVALID_REQUEST', 'data/ must not be a symlink')
    path = Path(value).resolve()
    if not path.is_relative_to(data_root.resolve()):
        raise Failure('INVALID_REQUEST', f'{field} must be under data/')
    return path


def validate_request(request):
    if not isinstance(request, dict):
        raise Failure('INVALID_REQUEST', 'Request must be a JSON object')
    mode = request.get('mode')
    if mode not in MODES:
        raise Failure('INVALID_REQUEST', 'Unknown mode')
    profile = request.get('project_profile', 'teaching')
    if not isinstance(profile, str) or profile not in PROFILES:
        raise Failure('UNSUPPORTED_PROFILE', 'Expected teaching or cjson')
    if not all(isinstance(request.get(k), str) and request[k] for k in ('repo', 'base', 'target')):
        raise Failure('INVALID_REQUEST', 'repo, base and target are required')
    if not COMMIT_RE.fullmatch(request['base']) or not COMMIT_RE.fullmatch(request['target']):
        raise Failure('INVALID_REQUEST', 'base and target must be full 40-character commit SHAs')
    if request['base'].lower() == request['target'].lower():
        raise Failure('INVALID_REQUEST', 'base and target must identify different commits')
    repo = data_path(request['repo'], 'repo')
    if not repo.is_dir():
        raise Failure('INVALID_REQUEST', 'Repository does not exist')
    if mode in ('e11-b', 'e12'):
        candidate = data_path(request.get('candidate'), 'candidate')
        if not candidate.is_file():
            raise Failure('INVALID_REQUEST', 'candidate does not exist')
        if profile == 'cjson':
            broken = data_path(request.get('broken_dockerfile'), 'broken_dockerfile')
            if not broken.is_file():
                raise Failure('INVALID_REQUEST', 'broken_dockerfile does not exist')
    if profile == 'teaching' and 'broken_dockerfile' in request:
        raise Failure('INVALID_REQUEST', 'broken_dockerfile is only supported for cjson')
    if mode == 'e11-b':
        fixed = data_path(request.get('fixed_report'), 'fixed_report')
        if not fixed.is_file():
            raise Failure('INVALID_REQUEST', 'fixed_report does not exist')
    if 'fixed_report_sha256' in request:
        digest = request['fixed_report_sha256']
        if mode != 'e11-b' or not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
            raise Failure('INVALID_REQUEST', 'fixed_report_sha256 requires e11-b and a lowercase SHA256')
    if mode == 'e12' and 'fixed_report' in request:
        raise Failure('INVALID_REQUEST', 'E12 must consume the current incremental report, not fixed_report')
    if 'expected_output' in request and (not isinstance(request['expected_output'], str) or not request['expected_output']):
        raise Failure('INVALID_REQUEST', 'expected_output must be a non-empty string')
    timeout = request.get('build_timeout', 600)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
        raise Failure('INVALID_REQUEST', 'build_timeout must be finite positive seconds')
    return request

def check_envelope(report, commit, kind=None):
    if report.get('schema_version') != 'e11e12-1':
        raise Failure('SCHEMA_MISMATCH', 'Expected e11e12-1')
    if report.get('commit') != commit:
        raise Failure('STALE_REPORT', 'Report belongs to another commit')
    if report.get('status') != 'SUCCEEDED':
        raise Failure('UPSTREAM_FAILED', 'Upstream stage did not succeed')
    if kind and report.get('kind') != kind:
        raise Failure('ARTIFACT_TYPE_MISMATCH', kind)

def load_artifact(path, expected_sha256):
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=expected_sha256:
        raise Failure('ARTIFACT_HASH_MISMATCH','Artifact content changed during transfer')
    return json.loads(data)
