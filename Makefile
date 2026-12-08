.PHONY: all test tests integration_test integration_tests lint format type build check help

all: help

TEST_FILE ?= tests/unit_tests/

# Outbound network is blocked. Loopback stays open for the asyncio event loop.
test tests:
	uv run --group test pytest --allow-hosts=127.0.0.1,::1 $(TEST_FILE)

# Live tests. Skipped unless FLASHALPHA_API_KEY is set. One API call per tool.
integration_test integration_tests:
	uv run --group test --group test_integration pytest -v tests/integration_tests/

lint:
	uv run --group lint ruff check .
	uv run --group lint ruff format . --diff

format:
	uv run --group lint ruff format .
	uv run --group lint ruff check --fix .

type:
	uv run --group typing --group test mypy langchain_flashalpha

build:
	uv build

check: build
	uvx twine check dist/*

help:
	@echo 'test               - run unit tests (no network)'
	@echo 'integration_test   - run live tests (needs FLASHALPHA_API_KEY)'
	@echo 'lint / format      - ruff'
	@echo 'type               - mypy'
	@echo 'build / check      - build sdist and wheel, run twine check'
