"""Test a codemod with its cases: Python snippets in a Markdown file, before and after the codemod.

A file holds a case under each `###` heading, as fenced `python` blocks: two for a module's text before and after the
codemod, one for text it must leave as it is. Anything else in the file is prose for its reader. `cases` reads them,
and `check` runs one through the codemod, and through it again, which must change nothing. Neither needs pytest; the
README shows them in a pytest test.
"""

from __future__ import annotations

import difflib
from typing import TYPE_CHECKING, Final, NamedTuple

from brash import run
from brash.registry import CODEMODS

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from pathlib import Path

    from brash.command import Command
    from brash.config import Config

_FENCE: Final = "```"


class Case(NamedTuple):
    """A module's text, and what a codemod makes of it."""

    #: The heading the case is under.
    title: str
    #: The module's text before the codemod.
    before: str
    #: Its text after the codemod, or None for text the codemod must leave as it is.
    after: str | None


def cases(path: Path) -> list[Case]:
    """Read the cases in a Markdown file.

    Returns:
        The cases, in the file's order.

    Raises:
        ValueError: When a heading has no snippet under it, or more than two, or a snippet has no heading.
    """
    found: list[Case] = []
    title: str | None = None
    snippets: list[str] = []
    snippet: list[str] | None = None
    for number, line in enumerate([*path.read_text(encoding="utf-8").splitlines(), "### "], start=1):
        if snippet is not None:
            if line == _FENCE:
                snippets.append("".join(f"{inner}\n" for inner in snippet))
                snippet = None
            else:
                snippet.append(line)
        elif line == f"{_FENCE}python":
            snippet = []
        elif line.startswith("#"):
            if title is not None or snippets:
                found.append(_case(title, snippets, f"{path}:{number}"))
            title = line.removeprefix("### ") if line.startswith("### ") else None
            snippets = list[str]()
    return found


def check(
    case: Case,
    names: Iterable[str],
    *,
    codemods: Mapping[str, type[Command]] = CODEMODS,
    filename: str | None = None,
    config: Config | None = None,
) -> None:
    """Run a case through the codemods named, and again through them, as `brash.run.rewrite` runs them.

    Args:
        case: The case.
        names: The codemods to run, of `codemods`, in order.
        codemods: Each codemod there is by name: brash's own, unless a project's are given with them.
        filename: The file's path, for a codemod held to some files, or None for text with no file.
        config: The project's settings, for a codemod that reads one: every one at its default, when not given.

    Raises:
        AssertionError: With the diff, when they do not make the case's text after of its text before, or leave it
            as it is where it has none, or when they change what they wrote.
    """
    names = list(names)
    expected = case.before if case.after is None else case.after
    once = run.rewrite(case.before, names, filename=filename, codemods=codemods, config=config)
    if once != expected:
        raise AssertionError(f"{case.title}: not the text expected\n{_diff(expected, once, 'expected', 'actual')}")
    twice = run.rewrite(once, names, filename=filename, codemods=codemods, config=config)
    if twice != once:
        raise AssertionError(f"{case.title}: a second run changes the first's\n{_diff(once, twice, 'first', 'second')}")


def _case(title: str | None, snippets: list[str], where: str) -> Case:
    match title, snippets:
        case str(), [source]:
            return Case(title, source, None)
        case str(), [before, after]:
            return Case(title, before, after)
        case _:
            raise ValueError(f"{where}: the case above ({title}) holds {len(snippets)} snippets, not one or two")


def _diff(expected: str, actual: str, before: str, after: str) -> str:
    lines = expected.splitlines(keepends=True), actual.splitlines(keepends=True)
    return "".join(difflib.unified_diff(*lines, before, after))
