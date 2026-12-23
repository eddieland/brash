"""The codemods' runner and command line: which files they take, what `--check` reports, and what gets written."""

from collections.abc import Collection
from pathlib import Path
from typing import Final, override
from unittest import mock

import libcst as cst
import pytest
from click.testing import CliRunner

from brash import main, registry, run
from brash.command import Command
from brash.registry import CODEMODS

BEFORE: Final = "LIMIT = 3\n"
AFTER: Final = "from typing import Final\n\nLIMIT: Final = 3\n"
#: A module two codemods change: `final-constants`, then `general-params`.
TWICE: Final = "LIMIT = 3\n\n\ndef count(items: list[int]) -> int:\n    return len(items)\n"


def invoke(*args: object) -> tuple[int, str]:
    result = CliRunner().invoke(main, [str(arg) for arg in args])
    return result.exit_code, result.output


def test_a_directory_gives_its_python_and_its_python_scripts_but_nothing_hidden_or_installed(tmp_path: Path) -> None:
    for name in ("a.py", "pkg/b.py", ".venv/c.py", "node_modules/d.py", "pkg/__pycache__/e.py", "notes.md"):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(BEFORE)
    (tmp_path / "fake").write_text(f"#!/usr/bin/env python3\n{BEFORE}")
    (tmp_path / "script").write_text("#!/bin/sh\n")
    (tmp_path / "LICENSE").write_text("MIT\n")

    assert run.files([tmp_path]) == [tmp_path / "a.py", tmp_path / "fake", tmp_path / "pkg" / "b.py"]


def test_a_file_named_outright_is_taken_whatever_its_name(tmp_path: Path) -> None:
    hidden = tmp_path / ".venv" / "c.pyi"
    hidden.parent.mkdir()
    hidden.write_text(BEFORE)

    assert run.files([hidden, hidden]) == [hidden]


def test_applying_rewrites_the_files_a_codemod_changes_and_no_other(tmp_path: Path) -> None:
    stale, clean = tmp_path / "stale.py", tmp_path / "clean.py"
    stale.write_text(BEFORE)
    clean.write_text(AFTER)
    written = clean.stat().st_mtime_ns

    code, output = invoke(tmp_path)

    assert (code, output) == (0, f"Rewrote {stale} (final-constants)\n")
    assert stale.read_text() == AFTER
    assert clean.stat().st_mtime_ns == written


def test_check_prints_the_diff_and_fails_and_changes_nothing(tmp_path: Path) -> None:
    stale = tmp_path / "stale.py"
    stale.write_text(BEFORE)

    code, output = invoke("--check", tmp_path)

    assert code == 1
    assert f"+++ {stale}" in output
    assert "-LIMIT = 3\n+from typing import Final\n+\n+LIMIT: Final = 3\n" in output
    assert "1 file would be rewritten; run `brash` without `--check`" in output
    assert stale.read_text() == BEFORE


def test_check_names_the_codemods_that_changed_a_file_in_the_order_they_ran_directly_above_its_diff(
    tmp_path: Path,
) -> None:
    stale = tmp_path / "stale.py"
    stale.write_text(TWICE)

    code, output = invoke("--check", tmp_path)

    assert code == 1
    assert output.splitlines()[:3] == [f"{stale}: final-constants, general-params", f"--- {stale}", f"+++ {stale}"]


def test_check_passes_and_says_nothing_when_no_codemod_has_anything_to_do(tmp_path: Path) -> None:
    (tmp_path / "clean.py").write_text(AFTER)

    assert invoke("--check", tmp_path) == (0, "")


def test_a_file_that_does_not_parse_fails_the_run_by_name_and_the_others_are_still_rewritten(tmp_path: Path) -> None:
    broken, stale = tmp_path / "broken.py", tmp_path / "stale.py"
    broken.write_text("LIMIT = (\n")
    stale.write_text(BEFORE)

    code, output = invoke(tmp_path)

    assert code == 1
    assert f"{broken}: final-constants: " in output
    assert "1 file could not be rewritten" in output
    assert stale.read_text() == AFTER
    assert broken.read_text() == "LIMIT = (\n"


def test_check_fails_on_a_file_that_does_not_parse_though_no_file_would_change(tmp_path: Path) -> None:
    broken = tmp_path / "broken.py"
    broken.write_text("LIMIT = (\n")
    (tmp_path / "clean.py").write_text(AFTER)

    code, output = invoke("--check", tmp_path)

    assert code == 1
    assert f"{broken}: final-constants: " in output
    assert "1 file could not be rewritten" in output


def test_many_files_are_rewritten_as_few_are(tmp_path: Path) -> None:
    for i in range(20):
        (tmp_path / f"m{i:02}.py").write_text(BEFORE if i % 2 else AFTER)

    rewrites = run.rewrite_all([tmp_path], list(CODEMODS))

    assert [r.path.name for r in rewrites] == [f"m{i:02}.py" for i in range(20)]
    assert [r.changed for r in rewrites] == [bool(i % 2) for i in range(20)]
    assert {r.after for r in rewrites} == {AFTER}


def test_list_names_every_codemod_and_needs_no_path() -> None:
    code, output = invoke("--list")

    assert code == 0
    assert output.splitlines() == [
        f"{name}  {codemod.DESCRIPTION}{' (off by default)' if codemod.OPT_IN else ''}"
        for name, codemod in CODEMODS.items()
    ]
    assert "explicit-override  " in output.splitlines()[-1]
    assert output.splitlines()[-1].endswith("(off by default)")


def test_no_path_is_a_usage_error() -> None:
    code, output = invoke()

    assert code == 2
    assert "Give the files or directories to rewrite." in output


@pytest.mark.parametrize("name", list(CODEMODS))
def test_every_codemod_has_a_description_and_leaves_alone_what_it_wrote(name: str) -> None:
    once = run.rewrite(BEFORE, [name])

    assert CODEMODS[name].DESCRIPTION
    assert run.rewrite(once, [name]) == once


class Unparseable(Command):
    """Append an `if` with no indent to a module of `LIMIT`: LibCST writes it, and Python does not parse it."""

    DESCRIPTION = "Write code that does not parse."

    @classmethod
    @override
    def wants(cls, source: str) -> bool:
        return "LIMIT" in source

    @override
    def transform_module_impl(self, tree: cst.Module) -> cst.Module:
        block = cst.If(cst.Name("True"), cst.IndentedBlock([cst.SimpleStatementLine([cst.Pass()])]))
        return tree.with_changes(body=[*tree.body, block], default_indent="")


class Unchanged(Command):
    """Give back the module it was given."""

    DESCRIPTION = "Change nothing."


#: brash's own codemods and the two above.
WITH_UNPARSEABLE: Final = {**CODEMODS, "unparseable": Unparseable, "unchanged": Unchanged}


def test_a_codemod_that_writes_code_that_does_not_parse_fails_by_name_with_the_line_and_the_reason() -> None:
    with pytest.raises(run.CodemodError, match=r"^unparseable: wrote code that does not parse: line 3: expected an "):
        run.rewrite("LIMIT: int = 3\n", ["unparseable"], codemods=WITH_UNPARSEABLE)


def test_a_file_a_codemod_would_leave_unparseable_is_left_as_it_was_with_every_codemods_change(tmp_path: Path) -> None:
    stale = tmp_path / "stale.py"
    stale.write_text(BEFORE)

    rewrite = run.rewrite_file(stale, ["final-constants", "unparseable"], WITH_UNPARSEABLE)

    assert (rewrite.before, rewrite.after, rewrite.changed) == (BEFORE, BEFORE, False)
    assert rewrite.error is not None
    assert rewrite.error.startswith("unparseable: wrote code that does not parse: line ")


@pytest.mark.parametrize("flags", [[], ["--check"]], ids=["apply", "check"])
def test_the_command_leaves_such_a_file_alone_and_fails_and_rewrites_the_others(
    tmp_path: Path,
    flags: list[str],
) -> None:
    broken, other = tmp_path / "broken.py", tmp_path / "other.py"
    broken.write_text(BEFORE)
    other.write_text("OTHER = 3\n")
    check = bool(flags)

    with mock.patch.object(registry, "registered", autospec=True, return_value=WITH_UNPARSEABLE):
        code, output = invoke(*flags, "--only", "final-constants", "--only", "unparseable", broken, other)

    assert code == 1
    assert f"{broken}: unparseable: wrote code that does not parse: line 5: " in output
    assert "1 file could not be rewritten" in output
    assert broken.read_text() == BEFORE
    assert (f"+++ {other}" in output) is check
    assert other.read_text() == ("OTHER = 3\n" if check else "from typing import Final\n\nOTHER: Final = 3\n")


def test_a_module_that_did_not_parse_before_the_codemod_is_not_held_to_parse_after_it() -> None:
    source = "LIMIT: int = 3\n"
    with mock.patch.object(run, "_syntax_error", autospec=True, return_value=SyntaxError("newer syntax")) as parsed:
        rewritten = run.rewrite(source, ["unparseable"], codemods=WITH_UNPARSEABLE)

    assert rewritten == f"{source}if True:\npass\n"
    assert parsed.call_args_list == [mock.call(rewritten), mock.call(source)]


def test_no_module_is_parsed_again_where_no_codemod_changed_it() -> None:
    with mock.patch.object(run, "_syntax_error", autospec=True) as parsed:
        assert run.rewrite(AFTER, list(WITH_UNPARSEABLE.keys() - {"unparseable"}), codemods=WITH_UNPARSEABLE) == AFTER

    parsed.assert_not_called()


def test_a_codemods_output_is_parsed_once_where_it_changed_the_module() -> None:
    with mock.patch.object(run, "_syntax_error", autospec=True, return_value=None) as parsed:
        run.rewrite(BEFORE, ["final-constants"])

    parsed.assert_called_once_with(AFTER)


def test_a_rewrite_names_the_codemods_that_changed_the_text_and_not_one_that_ran_and_left_it_as_it_was() -> None:
    names = ["final-constants", "unchanged", "general-params"]

    after, changed = run.rewrite_named(TWICE, names, codemods=WITH_UNPARSEABLE)

    assert after == run.rewrite(TWICE, names, codemods=WITH_UNPARSEABLE)
    assert changed == ("final-constants", "general-params")


def test_a_file_names_none_when_it_is_unchanged_or_a_codemod_failed(tmp_path: Path) -> None:
    clean, broken = tmp_path / "clean.py", tmp_path / "broken.py"
    clean.write_text(AFTER)
    broken.write_text(BEFORE)

    unchanged = run.rewrite_file(clean, ["final-constants", "unchanged"], WITH_UNPARSEABLE)
    failed = run.rewrite_file(broken, ["final-constants", "unparseable"], WITH_UNPARSEABLE)

    assert (unchanged.codemods, unchanged.error) == ((), None)
    assert failed.codemods == ()
    assert failed.error is not None


def test_a_file_with_crlf_line_endings_keeps_them_on_every_line_it_is_rewritten(tmp_path: Path) -> None:
    stale = tmp_path / "stale.py"
    stale.write_bytes(TWICE.replace("\n", "\r\n").encode())

    code, _ = invoke(tmp_path)

    written = stale.read_bytes()
    assert code == 0
    assert written == run.rewrite(TWICE, ["final-constants", "general-params"]).replace("\n", "\r\n").encode()
    assert written.count(b"\n") == written.count(b"\r\n")


def test_a_file_with_lf_line_endings_is_written_with_lf_whatever_the_platform_writes(tmp_path: Path) -> None:
    stale = tmp_path / "stale.py"
    stale.write_bytes(BEFORE.encode())
    opened = Path.open

    with mock.patch.object(Path, "open", autospec=True, side_effect=opened) as opening:
        run.rewrite_file(stale, ["final-constants"]).write()

    assert opening.call_args.kwargs["newline"] == "\n"
    assert stale.read_bytes() == AFTER.encode()


def test_a_file_with_a_byte_order_mark_keeps_it(tmp_path: Path) -> None:
    stale = tmp_path / "stale.py"
    stale.write_bytes(b"\xef\xbb\xbf" + BEFORE.encode())

    rewrite = run.rewrite_file(stale, ["final-constants"])
    rewrite.write()

    assert rewrite.before == BEFORE
    assert stale.read_bytes() == b"\xef\xbb\xbf" + AFTER.encode()


def test_a_file_that_declares_latin_1_is_read_and_written_back_in_it(tmp_path: Path) -> None:
    stale = tmp_path / "stale.py"
    source = '# -*- coding: latin-1 -*-\nLIMIT = 3\nNAME = "caf\xe9"\n'
    stale.write_bytes(source.encode("latin-1"))

    code, _ = invoke(tmp_path)

    assert code == 0
    assert stale.read_bytes() == run.rewrite(source, ["final-constants"]).encode("latin-1")


class Dash(Command):
    """Write `--` in a string as a dash, which Latin-1 does not have."""

    DESCRIPTION = "Write `--` as a dash."

    @override
    def leave_SimpleString(self, original_node: cst.SimpleString, updated_node: cst.SimpleString) -> cst.SimpleString:
        return updated_node.with_changes(value=updated_node.value.replace("--", "\N{EM DASH}"))


@pytest.mark.parametrize("flags", [[], ["--check"]], ids=["apply", "check"])
def test_a_file_whose_encoding_lacks_a_character_a_codemod_wrote_is_left_as_it_was_and_the_others_are_rewritten(
    tmp_path: Path,
    flags: Collection[str],
) -> None:
    latin, other = tmp_path / "latin.py", tmp_path / "other.py"
    source = b'# coding: latin-1\nNAME = "caf\xe9 -- bar"\n'
    latin.write_bytes(source)
    other.write_text('NAME = "a -- b"\n', encoding="utf-8")

    with mock.patch.object(registry, "registered", autospec=True, return_value={**CODEMODS, "dash": Dash}):
        code, output = invoke(*flags, "--only", "dash", latin, other)

    assert code == 1
    assert f"{latin}: a codemod wrote a character the file's encoding does not have: 'latin-1' codec " in output
    assert "1 file could not be rewritten" in output
    assert latin.read_bytes() == source
    assert other.read_text(encoding="utf-8") == ('NAME = "a -- b"\n' if flags else 'NAME = "a \N{EM DASH} b"\n')


def test_a_file_is_not_emptied_by_a_write_its_encoding_refuses(tmp_path: Path) -> None:
    kept = tmp_path / "kept.py"
    kept.write_text(BEFORE)

    with pytest.raises(UnicodeEncodeError):
        run.Rewrite(kept, BEFORE, "\N{EM DASH}\n", encoding="latin-1").write()

    assert kept.read_text() == BEFORE


def test_a_file_that_declares_an_encoding_there_is_not_fails_by_name(tmp_path: Path) -> None:
    broken = tmp_path / "broken.py"
    broken.write_bytes(b"# -*- coding: klingon -*-\nLIMIT = 3\n")

    code, output = invoke(tmp_path)

    assert code == 1
    assert f"{broken}: " in output
    assert "klingon" in output
    assert broken.read_bytes() == b"# -*- coding: klingon -*-\nLIMIT = 3\n"


def test_check_prints_the_same_diff_for_a_file_with_crlf_line_endings_as_with_lf(tmp_path: Path) -> None:
    stale = tmp_path / "stale.py"
    stale.write_bytes(BEFORE.encode())
    lf = invoke("--check", tmp_path)
    stale.write_bytes(BEFORE.replace("\n", "\r\n").encode())

    assert invoke("--check", tmp_path) == lf
