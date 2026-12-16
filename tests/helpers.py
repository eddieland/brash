"""What the codemods' tests share: each codemod's cases, read from a Markdown file of Python snippets.

`cases/<codemod>.md` holds a case under each `###` heading, as `brash.testing.cases` reads it: two fenced `python`
blocks for a module's text before and after the codemod, one for text it must leave as it is. A case is written there,
where it reads as the code it is, rather than as an escaped string in a test module.
"""

from pathlib import Path
from typing import Final, NamedTuple

import pytest
from _pytest.mark import ParameterSet

from brash import testing

#: Where each codemod's cases are, in a file named for it.
CASES: Final = Path(__file__).parent / "cases"


class Cases(NamedTuple):
    """A codemod's cases, each a `pytest.param` with its heading as its id."""

    #: A module's text before and after: `("before", "after")`.
    rewritten: list[ParameterSet]
    #: A module's text the codemod leaves as it is: `"source"`.
    left_alone: list[ParameterSet]


def cases(codemod: str) -> Cases:
    """Read a codemod's cases from `cases/<codemod>.md`.

    Returns:
        The cases, in the file's order.
    """
    found = testing.cases(CASES / f"{codemod}.md")
    return Cases(
        [pytest.param(case.before, case.after, id=case.title) for case in found if case.after is not None],
        [pytest.param(case.before, id=case.title) for case in found if case.after is None],
    )
