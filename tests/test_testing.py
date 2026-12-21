"""`brash.testing`: the cases it reads from Markdown, and what `check` holds a codemod to."""

import re
import subprocess
import sys
from pathlib import Path
from typing import Final, override

import libcst as cst
import pytest

from brash.command import Command
from brash.config import Config
from brash.registry import CODEMODS
from brash.testing import Case, cases, check
from tests.helpers import CASES

#: A project that names two generic types of its own, which `type-aliases-extend-generics.md` is written for.
EXTENDED: Final = Config.model_validate({"extend-generics": ["numpy.typing.NDArray", "app.tables.Table"]})
BEFORE: Final = "LIMIT = 3\n"
AFTER: Final = "from typing import Final\n\nLIMIT: Final = 3\n"
FENCED: Final = "```python\n{}```\n"


class Again(Command):
    """Append `again` to every module, so a second run changes what the first wrote."""

    DESCRIPTION = "Append `again`."

    @override
    def transform_module_impl(self, tree: cst.Module) -> cst.Module:
        return tree.with_changes(body=[*tree.body, cst.SimpleStatementLine([cst.Expr(cst.Name("again"))])])


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "cases.md"
    path.write_text(text)
    return path


def test_a_file_gives_its_cases_in_order_and_takes_the_rest_as_prose(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        "# Final constants\n\nProse.\n\n## Rewritten\n\n### A constant\n\n"
        + FENCED.format(BEFORE)
        + "\nbecomes\n\n"
        + FENCED.format(AFTER)
        + "\n## Left alone\n\n### A local\n\n"
        + FENCED.format("def f():\n    x = 3\n"),
    )

    assert cases(path) == [Case("A constant", BEFORE, AFTER), Case("A local", "def f():\n    x = 3\n", None)]


@pytest.mark.parametrize(
    ("text", "line", "count"),
    [
        ("### Empty\n\nNothing here.\n\n### Next\n\n" + FENCED.format(BEFORE), 5, 0),
        ("### Three\n\n" + FENCED.format(BEFORE) * 3, 12, 3),
        (FENCED.format(BEFORE) + "\n### After\n\n" + FENCED.format(BEFORE), 5, 1),
    ],
    ids=["no snippet", "three snippets", "a snippet with no heading"],
)
def test_a_heading_with_no_snippet_or_more_than_two_or_a_snippet_with_none_fails_at_its_line(
    tmp_path: Path,
    text: str,
    line: int,
    count: int,
) -> None:
    path = write(tmp_path, text)

    with pytest.raises(
        ValueError,
        match=rf"^{re.escape(str(path))}:{line}: the case above \(.*\) holds {count} snippets",
    ):
        cases(path)


@pytest.mark.parametrize("path", sorted(CASES.glob("*.md")), ids=lambda path: path.stem)
def test_every_case_brash_has_passes_with_its_codemod(path: Path) -> None:
    name = path.stem.removesuffix("-extend-generics")
    config = EXTENDED if name != path.stem else None
    # `# brash: ignore`'s cases are no one codemod's, and run through every one.
    names = list(CODEMODS) if name == "ignore" else [name]

    for case in cases(path):
        check(case, names, config=config)


def test_a_case_passes_where_the_codemod_writes_its_text_after_and_leaves_alone_what_it_wrote() -> None:
    check(Case("A constant", BEFORE, AFTER), ["final-constants"])
    check(Case("A final constant", AFTER, None), ["final-constants"])


def test_a_case_fails_with_the_diff_where_the_codemod_writes_other_text() -> None:
    with pytest.raises(AssertionError, match="A constant: not the text expected\n") as failed:
        check(Case("A constant", BEFORE, "LIMIT: int = 3\n"), ["final-constants"])

    assert "-LIMIT: int = 3\n+from typing import Final\n" in str(failed.value)


def test_a_case_to_leave_alone_fails_with_the_diff_where_the_codemod_changes_it() -> None:
    with pytest.raises(AssertionError, match="Left alone: not the text expected\n") as failed:
        check(Case("Left alone", BEFORE, None), ["final-constants"])

    assert "--- expected\n+++ actual\n" in str(failed.value)


def test_a_case_fails_with_the_diff_where_a_second_run_changes_what_the_first_wrote() -> None:
    with pytest.raises(AssertionError, match="Twice: a second run changes the first's\n") as failed:
        check(Case("Twice", BEFORE, f"{BEFORE}again\n"), ["again"], codemods={**CODEMODS, "again": Again})

    assert "--- first\n+++ second\n" in str(failed.value)
    assert "+again\n" in str(failed.value)


def test_importing_it_imports_no_pytest() -> None:
    code = "import sys, brash.testing; sys.exit('pytest' in sys.modules)"

    # A fresh interpreter, since this one has pytest; it runs a fixed command, so S603's concern does not apply.
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0  # noqa: S603
