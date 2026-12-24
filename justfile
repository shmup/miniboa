set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]
set shell := ["bash", "-cu"]

default:
    @just --list

test *args:
    uv run --extra dev pytest {{args}}

lint:
    uv run --extra dev ruff check src/

fix:
    uv run --extra dev ruff check --fix src/

fmt:
    uv run --extra dev ruff format src/

check: lint test

build:
    uv build

sync:
    uv sync --extra dev
