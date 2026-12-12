# A11 Dependency Assurance Platform

A11 maintains a restricted C/GNU Make dependency checking and repair platform: full dynamic detection, historical-cache incremental detection, fixed Dockerfile candidate verification, and validated missing-dependency repair. A single asynchronous API coordinates four independent role containers. Prometheus and Grafana observe API/EChecker; structured logs associate job and trace IDs.

## Start here

- [Install a Linux/amd64 release](deploy/release/README.md) · [Release downloads](https://github.com/MaxizYB/DevOps_A11/releases)
- [System architecture](docs/architecture/README.md)
- [Developer guide and commands](docs/development/README.md)
- [Collaboration policy](docs/development/collaboration.md)
- [API contract](docs/api/README.md)
- [Deployment, monitoring and release](docs/operations/README.md)
- [Course history and migration index](docs/course/README.md)

## Developer workflow

```sh
make doctor
make test
make build
make test-e2e
```

Linux with Git, Make, GCC, strace and Python 3.11+ for local real detector tests; Docker Engine/Compose for image and end-to-end tests. Install the locked Python dependencies in an isolated environment. `make ci` runs the full gate against the actual product image. Use a new Issue/branch, validate and self-review the PR (peer review recommended), wait for required CI, then merge to main.

## Run the platform

Configure private `.env` (see `.env.example` and operations guide), then `make prepare`, `make up`, `make status`. UI-independent HTTP client: `PYTHONPATH=src:. python3 -m a11_devops.gateway.client --request data/platform-demo/request.json --key demo-001 --out work/demo-001`. Only use trusted projects on the private deployment. `make down` stops this stack without deleting runtime data.

## Repository map

```text
src/a11_devops/        one maintained package, five roles + orchestration/common
contracts/            current external and internal contracts
tests/                unit, contract, integration, resilience, end-to-end, benchmarks, fixtures and oracles
deploy/               runtime image, Compose, Prometheus, Grafana
scripts/              tooling, CI, local candidate packaging
examples/             supported projects and examples
docs/                 architecture, development, API, operations, ADRs, course history
work/ and data/       ignored runtime evidence and project inputs
```

## Scope

The platform supports the teaching and cJSON profiles and independent full and incremental checks for supported GNU Make projects. Downstream jobs run in the DRAFT-verified or operator-prepared environment. The A11 release line is independent of the historical course snapshot at `course-final-2026`.
