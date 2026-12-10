#!/bin/sh
set -e

# An inherited PYTHONPATH with another version's site-packages can break pydantic_core.
export PYTHONPATH=

if [ ! -x .venv/bin/pytest ]; then
    printf 'falta .venv: ejecuta uv sync primero\n' >&2
    exit 1
fi

pytest_status='FALLA (no ejecutado)'
ruff_check_status='FALLA (no ejecutado)'
ruff_format_status='FALLA (no ejecutado)'
mypy_status='FALLA (no ejecutado)'

summary() {
    printf '\npytest: %s\n' "$pytest_status"
    printf 'ruff check: %s\n' "$ruff_check_status"
    printf 'ruff format --check: %s\n' "$ruff_format_status"
    printf 'mypy: %s\n' "$mypy_status"
}
trap summary 0

pytest_status=FALLA
.venv/bin/pytest
pytest_status=OK

ruff_check_status=FALLA
.venv/bin/ruff check .
ruff_check_status=OK

ruff_format_status=FALLA
.venv/bin/ruff format --check .
ruff_format_status=OK

mypy_status=FALLA
.venv/bin/mypy
mypy_status=OK
