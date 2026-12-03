#!/bin/sh
set -e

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
uv run --locked --offline pytest
pytest_status=OK

ruff_check_status=FALLA
uv run --locked --offline ruff check .
ruff_check_status=OK

ruff_format_status=FALLA
uv run --locked --offline ruff format --check .
ruff_format_status=OK

mypy_status=FALLA
uv run --locked --offline mypy
mypy_status=OK
