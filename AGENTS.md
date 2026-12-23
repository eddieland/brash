# AGENTS.md

Instructions for any agent working in this repository. Humans should read it too.

brash is a command line that rewrites Python with codemods, and checks that none has anything left to rewrite. Read
`README.md` first: what each codemod does, how a project registers its own, and how to add one here.

This repository was made from [eddieland/python-template](https://github.com/eddieland/python-template) with Copier,
and `.copier-answers.yml` records the template version. The sections down to "Changelog" are the template's, shared by
every repository made from it: a change to them goes to the template first, and reaches here by
`uvx copier update --trust`. Add what is this project's own in sections below them.

## Commands

```sh
uv sync                                           # install, with every dev tool; use uv for everything, never pip
make fmt                                          # rewrite files: brash's codemods, ruff, rumdl
make lint                                         # check only: ruff, brash, pyrefly, rumdl, actionlint, zizmor
make test                                         # every test
uv run pytest -q tests/test_<topic>.py -k <name>  # one file, or one test in it
make all                                          # fmt, then lint and test
uv build                                          # the wheel and sdist, versioned from the latest `v*` tag
make docs                                         # the docs, as Read the Docs builds them: a warning fails it
```

## How to work

- Work on a branch and open a pull request; never push to `main`. One concern per pull request, kept small.
- Pull requests are squash-merged into one commit on `main`: give the pull request and its commit the same title, one a
  person can read, with a conventional commit prefix.
- Run `make all` before every push. Say in the pull request what changed, how you checked it and what you could not
  check.
- Open it as a draft. A fresh reviewer (an agent that did not write it) reads the diff, and its findings are settled,
  before it merges. Leave merging to the maintainer unless they say otherwise.
- Record in the repository what a future session needs (a decision, a trap, a measurement): nothing else is kept.
- A change to what other projects rely on (public functions, their arguments and errors, a command's flags and exit
  codes) says so in its pull request.
- When unsure, prefer the smaller change and leave a note in the pull request. Do not invent requirements.
- Never edit `.github/workflows/` unless the task is about CI, and say so in the pull request.
- Add a runtime dependency only when the stdlib makes the code materially worse, and say why in the pull request and
  in a comment beside it in `pyproject.toml`. A command line is `click`, never argparse. A dev-only tool gets a comment
  where it is configured saying what it is for.
- Commit `uv.lock` with a change to the dependencies: CI refuses one that is out of date.

## Code conventions

`make lint` enforces the style, the docstrings and the types (the tests' types too). What it cannot check:

- Fix the code, not the rule: opt out of a lint rule with a commented `ignore` entry or a `noqa` with a code, and never
  narrow `select`.
- Maximum line length is 120 characters, for every file type; only a long URL, a Markdown table or a code block may
  pass it. The lint checks Python and Markdown only. Do not reflow existing text to fill it.
- A parameter takes the most general type its body needs (`Iterable`, `Collection`, `Sequence`, `Mapping`,
  `AbstractSet`); a return keeps the concrete type it builds.
- brash turns a comment directly above a constant or field into a `#:` doc comment, which says what the name is. A note
  on why the code is so stays a plain `#`, with a blank line below it or beside the value.
- A frozen dataclass holds no mutable collection type. No global mutable state.
- Modules are in newspaper order: the docstring, what Python needs at import time, the public names, most important
  first, then the private helpers, each below the first function that calls it.
- A public name added to `__all__` shows on the docs' API page by its docstring.

## Tests

- New behavior has a test: a plain function in `tests/test_<topic>.py`, whose name says the behavior it pins.
- Patch with `unittest.mock` as context managers (`with mock.patch.object(..., autospec=True):`), never
  `monkeypatch`, and spec every mock.
- A warning fails the test that raised it. No network in tests.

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
- Never create, move or delete a `v*` tag by hand: the Tag workflow creates it.
- After a release, the next change a user can see adds a new `## X.Y.Z (unreleased)` section above it. CI fails if
  the newest release still says `unreleased`, or if its section gained an entry after the tag.

## brash

- A codemod's behaviour is its cases: a change to what one rewrites or leaves alone changes `tests/cases/<name>.md`
  and its paragraph in `README.md` in the same pull request.
- brash is a published library. What other projects rely on is the command's flags and exit codes, `[tool.brash]`,
  `brash.command.Command` and `brash.run.rewrite`: a change to one says so in its pull request.
- A codemod here decides from the module's text and syntax alone, so it works in any project: it never imports or runs
  the code it rewrites, and reads nothing but that module. One that reads a project's own files is that project's,
  registered in its `pyproject.toml`.
- `README.md` describes what changed, where it describes that part, and `CHANGELOG.md` has its entry.
- A setting of `[tool.brash]` is a field of `brash.config.Config`.
- Runtime dependencies are `click`, `libcst` and `pydantic`. A fourth makes every project that installs brash install it
  too.
- `make fmt` runs the working tree's brash on brash itself, so a new or changed codemod may rewrite `src/` and `tests/`:
  commit what it wrote, or the lint fails.
- CI also runs the git hooks this repository publishes (`.pre-commit-hooks.yaml`) from the checkout:
  `uv run prek try-repo . --all-files`.

## brash's tests

- A codemod's cases are Python snippets in `tests/cases/<name>.md`, read by `tests/helpers.py`: two `python` blocks
  under a `###` heading are before and after, one is text it must leave alone. A new case goes there, not in an
  escaped string in a test module. `uv run pytest -q tests/test_final_constants.py` runs one codemod's cases.
- Every codemod leaves alone what it wrote: its test runs each case's output through it again, and `wants` says no
  to it.
- Every test directory has an `__init__.py`, so the tests import `tests.helpers`. A test module imports from no
  other test module.
- A test waits on a condition, never on time.

## Where to look

- `README.md`, "Adding a codemod to brash": the steps, in order, before you write one.
- `IDEAS.md`: codemods proposed, measured and turned down. Read it before you propose one, or widen one that exists.
  Never build a Shelved idea without the fact its "Reopen if" names, or a Rejected one. Do not settle a maintainer's
  decision by building: ask, or build the smaller form and say so in the pull request. Tick a step in the pull request
  that does it.
