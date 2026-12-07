"""Require a private password before enabling the monitoring profile."""
import os
from pathlib import Path
password=os.environ.get('GRAFANA_ADMIN_PASSWORD')
if not password:
    p=Path('.env')
    if p.is_file():
        if p.stat().st_mode & 0o077:raise SystemExit('.env must have mode 600')
        for line in p.read_text().splitlines():
            if line.startswith('GRAFANA_ADMIN_PASSWORD='):
                password=line.partition('=')[2].strip().strip('"\'')
if not password or password in {'admin','changeme','replace-me'}:
    raise SystemExit('Set a private GRAFANA_ADMIN_PASSWORD in the environment or .env (chmod 600).')
