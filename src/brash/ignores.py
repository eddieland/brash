"""`# brash: ignore`: a comment that keeps one statement out of a codemod, or out of every one.

The comment names the codemods, `# brash: ignore[final-constants, general-params]`, or none, `# brash: ignore`, for
all of them. It goes at the end of a simple statement's line, or of a compound statement's header, or on a line of its
own directly above the statement, with no blank line between:

    LIMIT = 3  # brash: ignore[final-constants]

    # brash: ignore[general-params]
    def total(costs: list[float]) -> float: ...

The statement, and everything in it, comes out of the codemod as it went in. A codemod rewrites the module as ever,
and `restore` then puts each such statement back as it was, and takes out an import the codemod added that nothing
uses once it is. So the comment works for every codemod, a project's as well as brash's own, without one of them
knowing it is there. A name in the comment that is no codemod is not reported.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Final, cast, override

import libcst as cst
from libcst.codemod.visitors import RemoveImportsVisitor
from libcst.helpers import get_full_name_for_node

if TYPE_CHECKING:
    from collections.abc import Sequence

    from libcst.codemod import CodemodContext

#: The comment, with the codemods it names between its brackets, if it has them.
DIRECTIVE: Final = re.compile(r"#\s*brash:\s*ignore\b(?:\[([^\]]*)\])?")

type _Statement = cst.SimpleStatementLine | cst.BaseCompoundStatement
type _Imported = tuple[str, str | None, str | None]


def restore(context: CodemodContext, name: str | None, before: cst.Module, after: cst.Module) -> cst.Module:
    """Put back as they were the statements of `before` whose comment keeps the codemod `name` off them.

    Args:
        context: The codemod's context, for taking out the imports it added and no longer needs.
        name: The codemod's name, as the comment would give it, or None when it has none, which only a comment that
            names no codemod keeps off a statement.
        before: The module the codemod was given.
        after: The module it made of it.

    Returns:
        `after` with each such statement as it was in `before`, and without an import the codemod added that nothing
        uses then; `before` itself where `after` does not have the same comments, which a codemod that took one
        out or added one would do, so that no statement is put back in the wrong place. Each is lifted, as `lift`
        does, and `before` is taken to be lifted already.
    """
    kept = _Kept(name)
    before.visit(kept)
    if not kept.statements or after is before:
        return after
    after = lift(after)
    again = _Kept(name)
    after.visit(again)
    if len(again.statements) != len(kept.statements):
        return before
    restored = after.visit(_Restore(name, kept.statements))
    if any(statement is before.body[0] for statement in kept.statements):
        # The comments directly above a module's first statement are its header's, and come back with it.
        restored = restored.with_changes(header=before.header)
    added = _imports(restored) - _imports(before)
    if not added:
        return restored
    for module, obj, asname in sorted(added, key=str):
        RemoveImportsVisitor.remove_unused_import(context, module, obj, asname)
    cleaned = RemoveImportsVisitor(context).transform_module(restored)
    return _unspaced(cleaned, kept.statements)


def lift(tree: cst.Module) -> cst.Module:
    """Move a `# brash: ignore` comment above a module's first statement from the module's header to the statement.

    libcst keeps the comments above a module's first statement in the module's header, where an import a codemod adds
    above the statement would come between them. The module's text is the same either way.

    Returns:
        The module, with the lines of its header from the first comment of the directive's block on, when the block
        directly above its first statement has one, among the statement's leading lines.
    """
    if not tree.body:
        return tree
    block = 0
    for line in reversed(tree.header):
        if line.comment is None:
            break
        block += 1
    start = len(tree.header) - block
    directives = [
        index
        for index, line in enumerate(tree.header[start:], start=start)
        if line.comment is not None and DIRECTIVE.search(line.comment.value)
    ]
    if not directives:
        return tree
    first = tree.body[0]
    lifted = first.with_changes(leading_lines=[*tree.header[directives[0] :], *first.leading_lines])
    return tree.with_changes(header=tree.header[: directives[0]], body=[lifted, *tree.body[1:]])


def ignores(statement: _Statement, name: str | None) -> bool:
    """Whether a statement's comment keeps the codemod `name` off it.

    Returns:
        True when a comment at the end of its line or header, or on a line directly above it, names the codemod or
        names none.
    """
    for comment in _comments(statement):
        for found in DIRECTIVE.finditer(comment):
            named = found.group(1)
            if named is None or (name is not None and name in {each.strip() for each in named.split(",")}):
                return True
    return False


class _Kept(cst.CSTVisitor):
    """The statements a comment keeps a codemod off, in the order a visit reaches them."""

    def __init__(self, name: str | None) -> None:
        super().__init__()
        self.name = name
        self.statements: list[_Statement] = []

    @override
    def on_visit(self, node: cst.CSTNode) -> bool:
        if isinstance(node, (cst.SimpleStatementLine, cst.BaseCompoundStatement)) and ignores(node, self.name):
            self.statements.append(node)
        return True


class _Restore(cst.CSTTransformer):
    """Put back each statement a comment keeps a codemod off, by the order a visit reaches it."""

    def __init__(self, name: str | None, originals: Sequence[_Statement]) -> None:
        super().__init__()
        self.name = name
        self.originals = originals
        self.reached = 0
        self.pending: list[int | None] = []

    @override
    def on_visit(self, node: cst.CSTNode) -> bool:
        if isinstance(node, (cst.SimpleStatementLine, cst.BaseCompoundStatement)) and ignores(node, self.name):
            self.pending.append(self.reached)
            self.reached += 1
        else:
            self.pending.append(None)
        return True

    @override
    def on_leave[N: cst.CSTNode](
        self,
        original_node: N,
        updated_node: N,
    ) -> N | cst.RemovalSentinel | cst.FlattenSentinel[N]:
        index = self.pending.pop()
        if index is None:
            return updated_node
        original = self.originals[index]
        if not isinstance(updated_node, (cst.SimpleStatementLine, cst.BaseCompoundStatement)):
            return cast("N", original)
        # An import the codemod added above the statement comes with a blank line below it, among the statement's.
        added = _blank(updated_node.leading_lines) - _blank(original.leading_lines)
        if added > 0:
            original = original.with_changes(
                leading_lines=[*updated_node.leading_lines[:added], *original.leading_lines],
            )
        return cast("N", original)


def _unspaced(tree: cst.Module, originals: Sequence[_Statement]) -> cst.Module:
    """Take off a put-back first statement the blank lines above it that the codemod's import, taken out, left.

    Returns:
        The module, with its first statement as it was where it is one of `originals` but for blank lines above it.
    """
    if not tree.body:
        return tree
    first = tree.body[0]
    bare = first.with_changes(leading_lines=[])
    for original in originals:
        if original.with_changes(leading_lines=[]).deep_equals(bare):
            return tree.with_changes(body=[original, *tree.body[1:]])
    return tree


def _blank(lines: Sequence[cst.EmptyLine]) -> int:
    """How many lines with no comment a statement's leading lines open with.

    Returns:
        The count.
    """
    count = 0
    for line in lines:
        if line.comment is not None:
            break
        count += 1
    return count


def _comments(statement: _Statement) -> list[str]:
    """The comments that can carry the directive for a statement.

    Returns:
        The comment at the end of its line or header, and those on the lines directly above it, or above its `def` or
        `class` below its decorators.
    """
    found: list[str] = []
    if isinstance(statement, cst.SimpleStatementLine):
        found.extend(_comment(statement.trailing_whitespace))
    elif isinstance(statement, cst.Match):
        # Its body is a list of cases, where every other compound statement has a block.
        found.extend(_comment(statement.whitespace_after_colon))
    else:
        body = statement.body
        if isinstance(body, cst.IndentedBlock):
            found.extend(_comment(body.header))
        elif isinstance(body, cst.SimpleStatementSuite):
            found.extend(_comment(body.trailing_whitespace))
    found.extend(_above(statement.leading_lines))
    if isinstance(statement, (cst.FunctionDef, cst.ClassDef)):
        found.extend(_above(statement.lines_after_decorators))
    return found


def _comment(whitespace: cst.TrailingWhitespace) -> list[str]:
    return [] if whitespace.comment is None else [whitespace.comment.value]


def _above(lines: Sequence[cst.EmptyLine]) -> list[str]:
    """The comments on the lines directly above a statement, with no blank line between.

    Returns:
        Their text, nearest last.
    """
    found: list[str] = []
    for line in reversed(lines):
        if line.comment is None:
            break
        found.append(line.comment.value)
    return found


def _imports(tree: cst.Module) -> set[_Imported]:
    """Every name a module imports, wherever it does, as `RemoveImportsVisitor` takes one.

    Returns:
        For each, the module, the name imported from it or None for the module itself, and the name it is bound to,
        or None for its own.
    """
    imports = _Imports()
    tree.visit(imports)
    return imports.found


class _Imports(cst.CSTVisitor):
    """The names a module imports, absolutely: a relative import or a star is no codemod's to add."""

    def __init__(self) -> None:
        super().__init__()
        self.found: set[_Imported] = set()

    @override
    def visit_Import(self, node: cst.Import) -> None:
        for alias in node.names:
            self.found.add((alias.evaluated_name, None, alias.evaluated_alias))

    @override
    def visit_ImportFrom(self, node: cst.ImportFrom) -> None:
        if node.relative or node.module is None or isinstance(node.names, cst.ImportStar):
            return
        module = get_full_name_for_node(node.module)
        if module is not None:
            for alias in node.names:
                self.found.add((module, alias.evaluated_name, alias.evaluated_alias))
