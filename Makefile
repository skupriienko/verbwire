PYTHON ?= python3

.PHONY: rust lint typecheck test build clean verify

rust:
	cargo build --release --manifest-path rust/Cargo.toml
	cargo test --manifest-path rust/Cargo.toml

lint:
	ruff check src tests examples

typecheck:
	mypy --strict src/verbwire

test:
	pytest -q

build:
	$(PYTHON) -m build --sdist --wheel

clean:
	rm -rf dist build *.egg-info src/*.egg-info

verify: rust lint typecheck test
