"""`brash -`: one module read from stdin and written to stdout, as an editor runs a formatter."""

import contextlib
from collections.abc import Collection, Iterable, Iterator
from pathlib import Path
from typing import Final, override
from unittest import mock

import pytest
from click.testing import CliRunner, Result

from brash import main, registry
from brash.registry import CODEMODS
from brash.type_aliases import TypeAliases

BEFORE: Final = "LIMIT = 3\n"
AFTER: Final = "from typing import Final\n\nLIMIT: Final = 3\n"


class AliasesUnderTests(TypeAliases):
    """`type-aliases`, held to the files under `tests/`."""

    @classmethod
    @override
    def covers(cls, filename: str | None) -> bool:
        return filename is not None and filename.startswith("tests/")


@pytest.fixture
def project(tmp_path: Path) -> Iterator[Path]:
    """A project with no settings of its own, run from its own directory."""
    (tmp_path / "pyproject.toml").write_text("[tool.brash]\n")
    with contextlib.chdir(tmp_path):
        yield tmp_path


def invoke(*args: object, stdin: str = BEFORE) -> Result:
    return CliRunner().invoke(main, [str(arg) for arg in args], input=stdin)


def test_a_module_from_stdin_is_rewritten_onto_stdout_and_no_file_is_touched(project: Path) -> None:
    (project / "app.py").write_text(BEFORE)

    result = invoke("-")

    assert (result.exit_code, result.stdout, result.stderr) == (0, AFTER, "")
    assert (project / "app.py").read_text() == BEFORE


def test_a_scripts_inline_metadata_with_crlf_line_endings_comes_back_as_it_went_in(project: Path) -> None:
    del project
    source = b'# /// script\r\n# dependencies = ["click"]\r\n# ///\r\nLIMIT = 3\r\n'

    result = CliRunner().invoke(main, ["-", "--only", "doc-comments"], input=source)

    assert (result.exit_code, result.stdout_bytes) == (0, source)


def test_a_module_is_written_as_utf_8_whatever_the_locale(project: Path) -> None:
    del project
    source = 'LIMIT = 3\nNAME = "caf\N{LATIN SMALL LETTER E WITH ACUTE} \N{SNOWMAN}"\n'

    result = CliRunner(charset="cp1252").invoke(main, ["-", "--only", "general-params"], input=source.encode())

    assert (result.exit_code, result.stdout_bytes) == (0, source.encode())


def test_a_module_no_codemod_changes_comes_back_as_it_went_in(project: Path) -> None:
    del project
    result = invoke("-", stdin=AFTER)

    assert (result.exit_code, result.stdout) == (0, AFTER)


def test_check_says_nothing_for_a_module_no_codemod_changes(project: Path) -> None:
    del project
    result = invoke("--check", "-", stdin=AFTER)

    assert (result.exit_code, result.stdout, result.stderr) == (0, "", "")


def test_check_prints_the_codemods_and_the_diff_under_the_stdin_filename_and_fails(project: Path) -> None:
    del project
    result = invoke("--check", "--stdin-filename", "src/app.py", "-")

    assert result.exit_code == 1
    assert result.stdout.splitlines()[:3] == ["src/app.py: final-constants", "--- src/app.py", "+++ src/app.py"]
    assert "-LIMIT = 3\n+from typing import Final\n+\n+LIMIT: Final = 3\n" in result.stdout


def test_check_names_the_module_dash_without_a_stdin_filename(project: Path) -> None:
    del project
    result = invoke("--check", "-")

    assert result.exit_code == 1
    assert result.stdout.splitlines()[:3] == ["-: final-constants", "--- -", "+++ -"]


def test_per_file_ignores_apply_to_the_stdin_filename(project: Path) -> None:
    (project / "pyproject.toml").write_text("[tool.brash.per-file-ignores]\n'tests/*' = ['final-constants']\n")

    ignored = invoke("--stdin-filename", "tests/x.py", "-")
    other = invoke("--stdin-filename", "src/x.py", "-")

    assert (ignored.exit_code, ignored.stdout) == (0, BEFORE)
    assert (other.exit_code, other.stdout) == (0, AFTER)


@pytest.mark.parametrize("flags", [[], ["--check"]], ids=["apply", "check"])
def test_a_stdin_filename_the_project_excludes_comes_back_unchanged(project: Path, flags: Collection[str]) -> None:
    (project / "pyproject.toml").write_text("[tool.brash]\nexclude = ['generated/']\n")

    result = invoke(*flags, "--stdin-filename", "generated/x.py", "-")

    assert (result.exit_code, result.stdout) == (0, "" if flags else BEFORE)


def test_a_codemod_that_does_not_cover_the_stdin_filename_does_not_run(project: Path) -> None:
    del project
    alias = "Pair = tuple[int, int]\n"
    codemods = {**CODEMODS, "type-aliases": AliasesUnderTests}

    with mock.patch.object(registry, "registered", autospec=True, return_value=codemods):
        covered = invoke("--only", "type-aliases", "--stdin-filename", "tests/x.py", "-", stdin=alias)
        uncovered = invoke("--only", "type-aliases", "--stdin-filename", "src/x.py", "-", stdin=alias)

    assert covered.stdout == "type Pair = tuple[int, int]\n"
    assert uncovered.stdout == alias


def test_a_module_that_does_not_parse_fails_on_stderr_and_writes_nothing_to_stdout(project: Path) -> None:
    del project
    result = invoke("--stdin-filename", "src/app.py", "-", stdin="def broken(:\n")

    assert (result.exit_code, result.stdout) == (1, "")
    assert result.stderr.startswith("src/app.py: final-constants: ")


def test_a_module_that_is_not_utf_8_fails_on_stderr_and_writes_nothing_to_stdout(project: Path) -> None:
    del project
    result = CliRunner().invoke(main, ["-"], input=b"NAME = '\xe9'\n")

    assert (result.exit_code, result.stdout) == (1, "")
    assert result.stderr.startswith("-: 'utf-8' codec can't decode byte 0xe9")


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["-", "."], "Give `-` alone"),
        (["--stdin-filename", "a.py", "."], "`--stdin-filename` names the module read from stdin"),
    ],
    ids=["dash-with-a-path", "stdin-filename-without-dash"],
)
def test_dash_with_another_path_or_a_stdin_filename_without_dash_is_a_usage_error(
    project: Path,
    args: Iterable[str],
    message: str,
) -> None:
    (project / "app.py").write_text(BEFORE)

    result = invoke(*args)

    assert result.exit_code == 2
    assert message in result.stderr
    assert (project / "app.py").read_text() == BEFORE
