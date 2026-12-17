.DEFAULT_GOAL := help

.PHONY: help all check fmt lint test hooks docs

help: ## Show this help
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z0-9_-]+:.*## / {printf "  \033[36m%-6s\033[0m %s\n", $$1, $$2}' \
		$(MAKEFILE_LIST)

all: fmt check ## Everything to run before committing: fmt, then check

check: lint test ## Verify without modifying files: lint, then test (what CI runs)

# brash runs first: a codemod adds an import unsorted, and ruff then sorts and formats it.
fmt: ## Run the formatters: brash (codemods), ruff (imports, trailing commas, format), rumdl
	uv run brash .
	uv run ruff check --select I,COM812 --fix .
	uv run ruff format .
	uv run rumdl fmt .

# zizmor runs offline, so the lint needs no GitHub token and gives the same answer on every machine.
lint: ## Lint and type check: ruff, brash, pyrefly, rumdl, actionlint, zizmor
	uv run ruff format --check .
	uv run ruff check .
	uv run brash --check .
	uv run pyrefly check
	uv run rumdl check .
	uv run actionlint
	uv run zizmor --offline --quiet .

test: ## Run the tests
	uv run pytest -q

hooks: ## Install the git hooks (prek): the formatters and linters on each commit
	uv run prek install

# The build Read the Docs runs, from the same dependency group: a warning fails it.
docs: ## Build the docs into docs/_build/html
	uv run --group docs sphinx-build --fail-on-warning --keep-going docs docs/_build/html
