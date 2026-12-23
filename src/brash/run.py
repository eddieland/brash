"""Run codemods over files: find the Python under the paths given, rewrite each file's text, and say what changed.

Nothing here prints, and only `Rewrite.write` writes a file: `rewrite_all` gives back each file's text before and
after, and the command line decides whether that is a file to write or a diff to fail on.
"""

from __future__ import annotations

import ast
import difflib
import io
import os
import re
import tokenize
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

from libcst.codemod import CodemodContext, TransformExit, TransformFailure, TransformSkip, TransformSuccess
from libcst.codemod import transform_module as apply

from brash.command import NAME, SETTINGS
from brash.config import Config
from brash.registry import CODEMODS

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Mapping, Sequence

    from brash.command import Command

#: Directories never searched, beside the hidden ones: other tools' files, and what a build leaves behind.
PRUNED: Final = frozenset({"__pycache__", "build", "dist", "node_modules", "site-packages", "venv"})
#: Below this many files a pool of processes costs more to start than it saves.
_SERIAL: Final = 8
#: The first line ending in a file's text, whichever of the three it is.
_NEWLINE: Final = re.compile(r"\r\n|\r|\n")


@dataclass(frozen=True)
class Rewrite:
    """What the codemods made of one file."""

    path: Path
    #: The file's text as it was read.
    before: str
    #: Its text after every codemod; equal to `before` when none changed it, or one failed.
    after: str
    #: Why a codemod could not run on the file, such as a syntax error, or None.
    error: str | None = None
    #: The names of the codemods that changed the file's text, in the order they ran: none when it is unchanged, or
    #: a codemod failed.
    codemods: tuple[str, ...] = ()
    #: The encoding the file declares, by a byte order mark or a coding comment, as Python reads it: UTF-8 when it
    #: declares none.
    encoding: str = "utf-8"
    #: The file's line ending, as its first line ends: `before` and `after` end every line with `\n` whatever it is.
    newline: str = "\n"

    @property
    def changed(self) -> bool:
        """Whether the codemods would rewrite the file."""
        return self.after != self.before

    def diff(self) -> str:
        """The change as a unified diff.

        Returns:
            The diff, empty when the file is unchanged.
        """
        before, after = self.before.splitlines(keepends=True), self.after.splitlines(keepends=True)
        return "".join(difflib.unified_diff(before, after, str(self.path), str(self.path)))

    def write(self) -> None:
        """Write `after` over the file, in its encoding and with its line ending, whatever the platform's.

        Raises:
            UnicodeEncodeError: When the encoding has no bytes for some of the text, before the file is touched.
        """
        # Opening the file empties it, so text its encoding refuses is refused first.
        self.after.encode(self.encoding)
        with self.path.open("w", encoding=self.encoding, newline=self.newline) as stream:
            stream.write(self.after)


def rewrite_all(
    paths: Iterable[Path],
    names: Sequence[str],
    codemods: Mapping[str, type[Command]] = CODEMODS,
    ignored: Mapping[Path, Collection[str]] | None = None,
    config: Config | None = None,
) -> list[Rewrite]:
    """Run the codemods named over every Python file under `paths`, changing none.

    Args:
        paths: Files, taken as Python whatever their names, and directories, searched for it.
        names: The codemods to run, of `codemods`, in order.
        codemods: Each codemod there is by name: brash's own, unless a project's are given with them.
        ignored: The codemods of `names` that do not run on a file, by the file's path as `files` gives it. Every
            one of them runs on a file that is not there.
        config: The project's settings, for a codemod that reads one: every one at its default, when not given.

    Returns:
        A rewrite for each file, in the files' order.
    """
    found = files(paths)
    off = ignored or {}
    each = [[name for name in names if name not in off[path]] if path in off else names for path in found]
    if len(found) < _SERIAL:
        return [rewrite_file(path, chosen, codemods, config) for path, chosen in zip(found, each, strict=True)]
    with ProcessPoolExecutor() as pool:
        every = len(found)
        return list(pool.map(rewrite_file, found, each, [codemods] * every, [config] * every, chunksize=16))


def files(paths: Iterable[Path]) -> list[Path]:
    """The Python files under `paths`, sorted, each once.

    A file named outright is taken as Python. A directory gives its `.py` files and its scripts that open with a
    Python shebang, such as the test fakes, but nothing under a hidden directory or one of `PRUNED`.

    Returns:
        The files.
    """
    found: set[Path] = set()
    for path in paths:
        if not path.is_dir():
            found.add(path)
            continue
        for directory, subdirectories, names in os.walk(path):
            subdirectories[:] = [d for d in subdirectories if d not in PRUNED and not d.startswith(".")]
            found.update(file for name in names if _is_python(file := Path(directory, name)))
    return sorted(found)


def rewrite_file(
    path: Path,
    names: Collection[str],
    codemods: Mapping[str, type[Command]] = CODEMODS,
    config: Config | None = None,
) -> Rewrite:
    """Run the codemods named over the file at `path`, without changing it, under the project's settings if given.

    The file is read as Python reads it, in the encoding it declares, and every line of its text ends in a plain
    newline: a codemod sees the same text whatever the file's encoding and line endings, and `Rewrite.write` puts
    both back.

    Returns:
        The file's text before and after, or the error that stopped a codemod or kept the file from being read.
    """
    try:
        before, encoding, newline = _decode(path.read_bytes())
    except (OSError, SyntaxError, LookupError, UnicodeDecodeError) as e:
        return Rewrite(path, "", "", error=str(e))
    try:
        after, changed = rewrite_named(before, names, filename=str(path), codemods=codemods, config=config)
        if after != before:
            after.encode(encoding)
    except CodemodError as e:
        return Rewrite(path, before, before, error=str(e), encoding=encoding, newline=newline)
    except UnicodeEncodeError as e:
        error = f"a codemod wrote a character the file's encoding does not have: {e}"
        return Rewrite(path, before, before, error=error, encoding=encoding, newline=newline)
    return Rewrite(path, before, after, codemods=changed, encoding=encoding, newline=newline)


def _decode(raw: bytes) -> tuple[str, str, str]:
    """Decode a Python file's bytes as Python does, in the encoding they declare, as Black does.

    Returns:
        The text, with a plain newline for every line ending; the encoding; and the line ending its first line has,
        a plain newline when it has none.

    Raises:
        SyntaxError: When the file declares an encoding there is not, or declares two.
        UnicodeDecodeError: When its bytes are not text in the encoding it declares.
    """
    encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
    text = raw.decode(encoding)
    first = _NEWLINE.search(text)
    newline = first.group() if first else "\n"
    return text.replace("\r\n", "\n").replace("\r", "\n"), encoding, newline


class CodemodError(Exception):
    """A codemod could not run on a module: it does not parse, or the codemod failed or wrote code that does not."""


def rewrite(
    source: str,
    names: Iterable[str],
    *,
    filename: str | None = None,
    codemods: Mapping[str, type[Command]] = CODEMODS,
    config: Config | None = None,
) -> str:
    """Run the codemods named, of `codemods`, over a module's text, each on what the one before it made.

    Args:
        source: The module's text.
        names: The codemods to run, of `codemods`, in order.
        filename: The file's path, for a codemod held to some files, or None for text with no file.
        codemods: Each codemod there is by name: brash's own, unless a project's are given with them.
        config: The project's settings, for a codemod that reads one: every one at its default, when not given.

    Returns:
        The module's text after the last of them.

    Raises:
        CodemodError: When one of them could not run, or wrote code that does not parse where the code it was given
            did.
    """
    return rewrite_named(source, names, filename=filename, codemods=codemods, config=config)[0]


def rewrite_named(
    source: str,
    names: Iterable[str],
    *,
    filename: str | None = None,
    codemods: Mapping[str, type[Command]] = CODEMODS,
    config: Config | None = None,
) -> tuple[str, tuple[str, ...]]:
    """Run the codemods named over a module's text, as `rewrite` does, and say which of them changed it.

    Args:
        source: The module's text.
        names: The codemods to run, of `codemods`, in order.
        filename: The file's path, for a codemod held to some files, or None for text with no file.
        codemods: Each codemod there is by name: brash's own, unless a project's are given with them.
        config: The project's settings, for a codemod that reads one: every one at its default, when not given.

    Returns:
        The module's text after the last of them, and the names of those that changed the text they were given, in
        the order they ran.

    Raises:
        CodemodError: When one of them could not run, or wrote code that does not parse where the code it was given
            did.
    """
    settings = config or Config()
    changed: list[str] = []
    for name in names:
        codemod = codemods[name]
        if not codemod.covers(filename) or not codemod.wants_in(source, settings):
            continue
        result = apply(codemod(CodemodContext(filename=filename, scratch={SETTINGS: settings, NAME: name})), source)
        match result:
            case TransformSuccess() if result.code == source:
                pass
            case TransformSuccess():
                # LibCST writes a tree's code without parsing it, so a codemod's bug would be written to every file it
                # changes. Only changed text is parsed, and only held to it where the text it was given parsed: LibCST
                # reads syntax newer than the running Python, and a file that worked before keeps working.
                if (error := _syntax_error(result.code)) and _syntax_error(source) is None:
                    raise CodemodError(f"{name}: wrote code that does not parse: line {error.lineno}: {error.msg}")
                source = result.code
                changed.append(name)
            case TransformSkip():
                pass
            case TransformFailure():
                raise CodemodError(f"{name}: {result.error}")
            case TransformExit():
                raise CodemodError(f"{name}: interrupted")
    return source, tuple(changed)


def _syntax_error(source: str) -> SyntaxError | None:
    """Why a module's text does not parse, by the stdlib's `ast`, as the running Python reads it.

    Returns:
        The error, or None when the text parses.
    """
    try:
        ast.parse(source)
    except SyntaxError as e:
        return e
    return None


def _is_python(file: Path) -> bool:
    """Whether a file found in a directory is Python: by its suffix, or with none, by its shebang.

    Returns:
        True for Python.
    """
    if file.suffix:
        return file.suffix == ".py"
    try:
        with file.open("rb") as stream:
            first = stream.readline(128)
    except OSError:
        return False
    return first.startswith(b"#!") and b"python" in first
