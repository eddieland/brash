"""Add a codemod's imports to a module, below what Python takes only at its top: the docstring and `__future__`.

libcst's `AddImportsVisitor` knows a docstring that is one string alone on its line, and a `__future__` import alone on
its. Any other, such as `from __future__ import annotations; import os` or a docstring of two strings side by side, it
puts the import above, where the module no longer compiles or has no docstring.
"""

from __future__ import annotations

import ast
from typing import TYPE_CHECKING

import libcst as cst
from libcst.codemod.visitors import AddImportsVisitor

if TYPE_CHECKING:
    from libcst.codemod import CodemodContext


def add(context: CodemodContext, tree: cst.Module) -> cst.Module:
    """Add to a module the imports scheduled by `AddImportsVisitor.add_needed_import`, where it has not got them.

    Returns:
        The module, with each import below its docstring and `__future__` imports.
    """
    top = 0
    while top < len(tree.body) and _stays_on_top(tree.body[top], first=top == 0):
        top += 1
    visitor = AddImportsVisitor(context)
    # The visitor has read what to import. libcst runs another over the whole module after a codemod, and would put
    # above the docstring what it does not see here.
    context.scratch.pop(AddImportsVisitor.CONTEXT_KEY, None)
    below = visitor.transform_module(tree.with_changes(body=tree.body[top:]))
    return below.with_changes(body=[*tree.body[:top], *below.body])


def last_line_on_top(module: ast.Module, source: str) -> int:
    """The last line that `add` puts no import above: the end of the docstring and the `__future__` imports.

    Args:
        module: The module's syntax tree.
        source: Its text, where a backslash joins a line to the next.

    Returns:
        The line's number, with what shares a line with one of them counted, or 0 for a module with neither.
    """
    lines = source.split("\n")
    documented = ast.get_docstring(module, clean=False) is not None
    last = 0
    for index, statement in enumerate(module.body):
        future = isinstance(statement, ast.ImportFrom) and statement.module == "__future__" and not statement.level
        if not (future or (index == 0 and documented) or statement.lineno <= last):
            break
        last = statement.end_lineno or statement.lineno
        while last < len(lines) and lines[last - 1].rstrip("\r").endswith("\\"):
            last += 1
    return last


def _stays_on_top(statement: cst.BaseStatement, *, first: bool) -> bool:
    """Whether a line of a module's statements holds its docstring, if it is the `first`, or a `__future__` import.

    Returns:
        True when it does, whatever else is on the line.
    """
    if not isinstance(statement, cst.SimpleStatementLine):
        return False
    match statement.body:
        case [cst.Expr(value=cst.SimpleString() | cst.ConcatenatedString() as text), *_] if first and isinstance(
            text.evaluated_value,
            str,
        ):
            return True
        case small:
            return any(
                isinstance(each, cst.ImportFrom)
                and isinstance(each.module, cst.Name)
                and each.module.value == "__future__"
                and not each.relative
                for each in small
            )
