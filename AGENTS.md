# AGENTS.md

Instructions for any agent working in this repository. Humans should read it too.

brash is a command line that rewrites Python with codemods, and checks that none has anything left to rewrite. Read
`README.md` first: what each codemod does, how a project registers its own, and how to add one here.

This repository was made from [eddieland/python-template](https://github.com/eddieland/python-template) with Copier,
and `.copier-answers.yml` records the template version. The sections down to "Tests" are the template's, shared by
every repository made from it: a change to them goes to the template first, and reaches here by
`uvx copier update --trust`. Add what is this project's own below them.

## How to work

- Small PRs. One concern per PR. Conventional commit messages.
- A codemod's behaviour is its cases: a change to what one rewrites or leaves alone changes `tests/cases/<name>.md`
  and its paragraph in `README.md` in the same PR.
- brash is a published library. A change to what other projects rely on (the command's flags and exit codes,
  `[tool.brash]`, `brash.command.Command`, `brash.run.rewrite`) says so in its PR.
- A codemod here reads nothing but the module it rewrites, so it works in any project. One that reads a project's
  own files is that project's, registered in its `pyproject.toml`.
- When unsure, prefer the smaller change and leave a note in the PR. Do not invent requirements.
- Never edit `.github/workflows/` unless the task is about CI, and say so in the PR.

## Toolchain

- Python 3.12+. Package layout `src/brash/`. CLI entry point `brash`.
- `uv` for everything: `uv sync`, `uv run`. `hatchling` builds it, and the version comes from the latest `v*` tag.
- Runtime dependencies are `click`, for the command line (never argparse), `libcst`, and `pydantic`, for
  `[tool.brash]`: a setting is a field of `brash.config.Config`. Adding a fourth makes every project that installs
  brash install it too: do it only when the stdlib makes the code materially worse, and say why in the PR. A
  dev-only tool gets a comment where it is configured saying what it is for.
- `make fmt`, then `make lint` and `make test`, before pushing: all three take seconds. `make check` is lint and test,
  and never rewrites files. CI runs the lint, and the tests under each supported Python.
- ruff selects every stable rule, and preview rules named one by one. Opt out with a commented `ignore` entry or a
  `noqa` with a code; never narrow `select`. `pyrefly` type-checks in strict mode. `pytest` runs in strict mode,
  where a warning fails the test that raised it. `rumdl` lints and formats Markdown; `actionlint` and `zizmor` lint
  the workflows, where every action is pinned to a commit.
- brash's codemods apply the conventions below that a program can: `make fmt` runs brash on its own code first,
  then ruff (imports, trailing commas, format) and rumdl, and `make lint` fails with the diff where a codemod would
  still change a file.
- `make docs` builds the docs as Read the Docs does, and a warning fails it. A public name added to `__all__` shows
  on the API page by its docstring.

## Formatting

Maximum line length is 120 characters, for every file type: Python (ruff), Markdown (rumdl), and the rest
(`.editorconfig`). Do not reflow existing text to fill 120 columns; wrap new or edited prose at 120. The exceptions
are lines that cannot be broken: long URLs, Markdown tables and code blocks.

## Code conventions

- Fully typed, `pyrefly` strict clean, the tests included.
- A public module, class, or function has a Google docstring, with Returns, Yields, and Raises sections that match
  its body. Every docstring opens with a one-line summary ending in a period.
- A parameter takes the most general type its body needs (`Iterable`, `Collection`, `Sequence`, `Mapping`,
  `AbstractSet`); a return keeps the concrete type it builds (`general-params`).
- A module constant is `UPPER_CASE` and `Final` (`final-constants`); a type alias is a `type` statement
  (`type-aliases`).
- A comment that says what a constant, a type alias, a dataclass or `NamedTuple` field, or an enum member is, is a
  `#:` doc comment directly above it (`doc-comments`). A note on why the code is so stays a plain `#`, with a blank
  line below it or beside the value.
- A frozen dataclass holds no mutable collection type.
- Modules are in newspaper order: the docstring, what Python needs at import time, the public names, most important
  first, then the private helpers, each below the first function that calls it.
- No global mutable state.
- A codemod decides from the module's text and syntax alone: it never imports or runs the code it rewrites.

## Tests

- pytest, plain functions, `tests/test_<topic>.py`. A test's name says the behaviour it pins.
- Patch with `unittest.mock` as context managers (`with mock.patch.object(..., autospec=True):`), never
  `monkeypatch`, and spec every mock.
- No network in tests.
- A codemod's cases are Python snippets in `tests/cases/<name>.md`, read by `tests/helpers.py`: two `python` blocks
  under a `###` heading are before and after, one is text it must leave alone. A new case goes there, not in an
  escaped string in a test module.
- Every codemod leaves alone what it wrote: its test runs each case's output through it again, and `wants` says no
  to it.
- Every test directory has an `__init__.py`, so the tests import `tests.helpers`. A test module imports from no
  other test module.
- A test waits on a condition, never on time.

## Changelog

`CHANGELOG.md` lists every change a user of the package can see, by release.

- Each released version has a section `## X.Y.Z (YYYY-MM-DD)`, newest first. The top section is
  `## X.Y.Z (unreleased)`, the next release.
- A change a user can see adds an entry to the top section, under `### Added`, `### Changed`, `### Fixed`, or
  `### Removed`, ending with a link to its pull request. An entry for a change that can break existing code starts
  with `**Breaking:**`. Before 1.0, a new feature or a breaking change raises the minor version in the heading, and a
  fix the patch version.
- A release is a pull request that writes the date (UTC) in place of `unreleased`, then a run of the Tag workflow,
  which refuses a heading with no date or for another version. The tag starts the Publish workflow.
- After a release, the next change a user can see adds a new `## X.Y.Z (unreleased)` section above it. CI fails if
  the newest release still says `unreleased`, or if its section gained an entry after the tag.

## Definition of done for a PR

- `make lint` and `make test` pass, and CI passes.
- New behavior has a test.
- `README.md` describes what changed, where it describes that part, and `CHANGELOG.md` has its entry.
