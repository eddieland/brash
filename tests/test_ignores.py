"""`# brash: ignore`: the statements it keeps out of a codemod, brash's own or a project's, and what it leaves alone."""

from typing import Final, override

import libcst as cst
import pytest
from libcst.codemod import CodemodContext

from brash import ignores, run
from brash.command import Command
from brash.registry import CODEMODS
from brash.testing import Case, check
from tests.helpers import cases

#: Every codemod brash has, those off by default among them.
EVERY: Final = list(CODEMODS)
CASES: Final = cases("ignore")


class Rename(Command):
    """A project's codemod: rename every `OLD` to `NEW`."""

    DESCRIPTION = "Rename `OLD` to `NEW`."

    @override
    def leave_Name(self, original_node: cst.Name, updated_node: cst.Name) -> cst.Name:
        return updated_node.with_changes(value="NEW") if original_node.value == "OLD" else updated_node


class Uncomment(Command):
    """Take the comment off the end of every statement's line, `# brash: ignore` among them."""

    DESCRIPTION = "Take off trailing comments."

    @override
    def leave_TrailingWhitespace(
        self,
        original_node: cst.TrailingWhitespace,
        updated_node: cst.TrailingWhitespace,
    ) -> cst.TrailingWhitespace:
        return updated_node.with_changes(comment=None, whitespace=cst.SimpleWhitespace(""))


#: brash's own codemods, with the project's under the names it registers them by.
WITH_PROJECTS: Final = {**CODEMODS, "rename": Rename, "uncomment": Uncomment}


@pytest.mark.parametrize(("before", "after"), CASES.rewritten)
def test_a_statement_the_comment_names_a_codemod_for_comes_out_of_it_as_it_went_in(before: str, after: str) -> None:
    assert run.rewrite(before, EVERY) == after
    assert run.rewrite(after, EVERY) == after


@pytest.mark.parametrize("source", CASES.left_alone)
def test_a_module_whose_only_rewrites_the_comment_keeps_off_is_left_byte_for_byte(source: str) -> None:
    assert run.rewrite(source, EVERY) == source


def test_final_constants_alone_leaves_the_constant_and_adds_no_import() -> None:
    source = "LIMIT = 3  # brash: ignore[final-constants]\n"

    assert run.rewrite(source, ["final-constants"]) == source


def test_a_projects_codemod_honours_the_comment_by_the_name_it_registers_it_under() -> None:
    source = "OLD = 1  # brash: ignore[rename]\nprint(OLD)\n"

    check(Case("rename", source, "OLD = 1  # brash: ignore[rename]\nprint(NEW)\n"), ["rename"], codemods=WITH_PROJECTS)
    check(
        Case("another", "OLD = 1  # brash: ignore[other]\n", "NEW = 1  # brash: ignore[other]\n"),
        ["rename"],
        codemods=WITH_PROJECTS,
    )


def test_a_codemod_run_without_a_name_honours_only_the_comment_that_names_none() -> None:
    source = "OLD = 1  # brash: ignore[rename]\nOLD = 2  # brash: ignore\n"

    result = Rename(CodemodContext()).transform_module(cst.parse_module(source))

    assert result.code == "NEW = 1  # brash: ignore[rename]\nOLD = 2  # brash: ignore\n"


def test_a_codemod_that_takes_the_comment_out_leaves_the_module_as_it_was() -> None:
    source = "LIMIT = 3  # brash: ignore[uncomment]\nOTHER = 4  # a note\n"

    assert run.rewrite(source, ["uncomment"], codemods=WITH_PROJECTS) == source


@pytest.mark.parametrize(
    ("comment", "name", "expected"),
    [
        ("# brash: ignore", "final-constants", True),
        ("# brash: ignore", None, True),
        ("#brash:ignore[final-constants]", "final-constants", True),
        ("# brash: ignore[doc-comments,  final-constants ]", "final-constants", True),
        ("# noqa: E501  # brash: ignore[final-constants]", "final-constants", True),
        ("# brash: ignore[doc-comments]", "final-constants", False),
        ("# brash: ignore[final-constants]", None, False),
        ("# brash: ignored", "final-constants", False),
        ("# brash ignore", "final-constants", False),
    ],
)
def test_which_comments_keep_which_codemod_off(comment: str, name: str | None, expected: bool) -> None:  # noqa: FBT001
    statement = cst.parse_module(f"LIMIT = 3  {comment}\n").body[0]
    assert isinstance(statement, cst.SimpleStatementLine)

    assert ignores.ignores(statement, name) is expected
