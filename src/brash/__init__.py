"""brash: codemods that hold a Python codebase to its conventions, applied to files or checked against them.

`brash PATHS` rewrites the Python under the paths with every codemod there is, brash's own in `registry.CODEMODS` and
those the project registers in its `pyproject.toml` or `brash.toml`, but for any it turns off there, for every file or
in its `per-file-ignores` for some, leaving alone the files its `exclude` there names, and `--check` changes nothing:
it prints the diff each would make and fails when there is one, which is how a lint holds a repository to them.
`brash -` rewrites one module read from stdin onto stdout instead, as an editor runs a formatter, with
`--stdin-filename` saying which file it is. A
codemod is a `libcst.codemod` command, so it keeps every comment and blank line it does not touch. A project that
runs on a Python older than a codemod's output needs says so with `target-version` there, or `--target-version` here,
and that codemod does not run. The README says how to add one.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING, Final

import click

from brash import config, registry, run

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Mapping, Sequence

    from brash.command import Command
    from brash.config import Project

#: The path that stands for stdin, and stdout, in place of files.
_STDIN: Final = Path("-")


def _target(_context: click.Context, _parameter: click.Parameter, target: str | None) -> str | None:
    """Check what `--target-version` was given.

    Returns:
        The target as it was given, or None when it was not.

    Raises:
        click.BadParameter: When it names no Python version.
    """
    if target is not None:
        try:
            config.python(target)
        except ValueError as e:
            raise click.BadParameter(f"{e}.") from e
    return target


@click.command()
@click.argument("paths", nargs=-1, type=click.Path(exists=True, allow_dash=True, path_type=Path))
@click.option("--check", is_flag=True, help="Change nothing: print the diff, and fail when there is one.")
@click.option(
    "--stdin-filename",
    "stdin_filename",
    type=click.Path(path_type=Path),
    metavar="PATH",
    help="With `-`, the path of the file read from stdin, for the project's `exclude` and `per-file-ignores`.",
)
@click.option(
    "--only",
    "names",
    multiple=True,
    metavar="NAME",
    help="Run this codemod alone; give it again for each. By default, those the project chooses.",
)
@click.option(
    "--target-version",
    "target",
    metavar="PY",
    callback=_target,
    help="The oldest Python the code runs on, as py310: a codemod whose output needs a later one does not run. "
    "By default, the project's `target-version`.",
)
@click.option("--list", "listing", is_flag=True, help="List the codemods and exit.")
def main(
    *,
    paths: tuple[Path, ...],
    check: bool,
    stdin_filename: Path | None,
    names: tuple[str, ...],
    target: str | None,
    listing: bool,
) -> None:
    """Rewrite the Python under PATHS, files or directories, with every codemod; or `-`, stdin onto stdout."""
    project, codemods, chosen = _registered(names, target)
    if listing:
        for name, codemod in codemods.items():
            click.echo(f"{name}  {codemod.DESCRIPTION}{' (off by default)' if codemod.OPT_IN else ''}")
        return
    if not paths:
        raise click.UsageError("Give the files or directories to rewrite.")
    if _STDIN in paths:
        if len(paths) > 1:
            raise click.UsageError("Give `-` alone: it reads one module from stdin.")
        _rewrite_stdin(project, codemods, chosen, stdin_filename, check=check)
        return
    if stdin_filename is not None:
        raise click.UsageError("`--stdin-filename` names the module read from stdin, and needs `-`.")
    _rewrite_files(project, codemods, chosen, paths, check=check)


def _rewrite_files(
    project: Project,
    codemods: Mapping[str, type[Command]],
    chosen: Sequence[str],
    paths: Iterable[Path],
    *,
    check: bool,
) -> None:
    """Rewrite the Python files under `paths`, or with `check`, print the diff each would have.

    Raises:
        click.ClickException: When a file could not be rewritten, or with `check`, when one would be.
    """
    found = [path for path in run.files(paths) if not project.excludes(path)]
    ignored = {path: names for path in found if (names := project.ignored(path))}
    rewrites = run.rewrite_all(found, chosen, codemods, ignored, project.config)
    failed = [rewrite for rewrite in rewrites if rewrite.error is not None]
    changed = [rewrite for rewrite in rewrites if rewrite.changed]
    for rewrite in failed:
        click.echo(f"{rewrite.path}: {rewrite.error}", err=True)
    for rewrite in changed:
        codemods_named = ", ".join(rewrite.codemods)
        if check:
            # A line above a diff's `---` header is no part of the patch, so the output still applies as one.
            click.echo(f"{rewrite.path}: {codemods_named}")
            click.echo(rewrite.diff(), nl=False)
        else:
            rewrite.write()
            click.echo(f"Rewrote {rewrite.path} ({codemods_named})")
    if failed:
        raise click.ClickException(f"{_files(len(failed))} could not be rewritten")
    if check and changed:
        raise click.ClickException(f"{_files(len(changed))} would be rewritten; run `brash` without `--check`")


def _rewrite_stdin(
    project: Project,
    codemods: Mapping[str, type[Command]],
    chosen: Sequence[str],
    filename: Path | None,
    *,
    check: bool,
) -> None:
    """Rewrite the module read from stdin onto stdout, or with `check`, print the diff, as for a file.

    The module is read and written as UTF-8, whatever the locale. The file it is, when named, decides as a file's path
    does which codemods run, and whether any does. Nothing else goes to stdout, so an editor can take what does as the
    module, and when the module cannot be read or rewritten, nothing goes there at all: the reason goes to stderr, and
    the exit code is 1.

    Raises:
        click.ClickException: With `check`, when a codemod would rewrite the module.
        click.exceptions.Exit: With 1, when the module is not UTF-8, or a codemod could not run on it.
    """
    label = _STDIN if filename is None else filename
    try:
        source = sys.stdin.buffer.read().decode("utf-8")
    except UnicodeDecodeError as e:
        click.echo(f"{label}: {e}", err=True)
        raise click.exceptions.Exit(1) from e
    if filename is not None:
        if project.excludes(filename):
            chosen = []
        off = project.ignored(filename)
        chosen = [name for name in chosen if name not in off]
    try:
        after, changed = run.rewrite_named(
            source,
            chosen,
            filename=None if filename is None else str(filename),
            codemods=codemods,
            config=project.config,
        )
    except run.CodemodError as e:
        click.echo(f"{label}: {e}", err=True)
        raise click.exceptions.Exit(1) from e
    if not check:
        # As bytes: text would be written in the locale's encoding, and with the platform's line endings.
        click.echo(after.encode("utf-8"), nl=False)
        return
    rewrite = run.Rewrite(label, source, after, codemods=changed)
    if rewrite.changed:
        click.echo(f"{label}: {', '.join(changed)}")
        click.echo(rewrite.diff(), nl=False)
        raise click.ClickException("1 file would be rewritten; run `brash` without `--check`")


def _registered(names: Collection[str], target: str | None) -> tuple[Project, dict[str, type[Command]], list[str]]:
    """The project this run is in, every codemod it has, and those it runs: `--only`'s, or the project's choice.

    Either way, a codemod whose output needs a later Python than the target does not run: `--target-version`'s, or
    the project's `target-version`.

    Returns:
        The project; each codemod by name, brash's own and then the project's, in the order they run on a file; and
        the names of those to run, in that order.

    Raises:
        click.ClickException: When the project's configuration is not one brash takes, registers a codemod that
            cannot be loaded, or selects or ignores one there is not, for every file or for some.
        click.BadParameter: When `--only` names no codemod.
    """
    try:
        project = config.load(Path.cwd())
        codemods = registry.registered(project)
        chosen = registry.selected(project, codemods)
    except (config.ConfigError, registry.RegistryError) as e:
        raise click.ClickException(str(e)) from e
    for name in names:
        if name not in codemods:
            raise click.BadParameter(f"{name!r} is not one of {', '.join(map(repr, codemods))}.", param_hint="'--only'")
    if names:
        chosen = [name for name in codemods if name in names]
    target = target or project.config.target_version
    if target is not None:
        oldest = config.python(target)
        chosen = [name for name in chosen if oldest >= codemods[name].MINIMUM_PYTHON]
    return project, codemods, chosen


def _files(count: int) -> str:
    return "1 file" if count == 1 else f"{count} files"
