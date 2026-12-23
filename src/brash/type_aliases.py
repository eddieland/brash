"""Spell an implicit type alias as a `type` statement, the one piece of 3.12 typing syntax ruff cannot hold.

ruff rewrites an alias annotated `TypeAlias` (UP040), but a bare `Name = <type expression>` is an assignment like any
other to it. Here `Outcome = Literal["packed", "skipped"]` becomes `type Outcome = Literal["packed", "skipped"]`.

An alias is a `CamelCase` name bound once, by an assignment among the module's own statements, to a `Literal`, a
generic type of the standard library (`tuple[str, int]`, `dict[str, Row]`, `Callable[[str], Reply]`, `Sequence[Row]`,
by the names in `GENERICS`), or a union of types, spelled `A | B`, `Union[A, B]`, or `Optional[A]`. ruff reports the
last two (UP007, UP045) and fixes neither in an assignment; in a `type` statement it writes the `|`.

A `type` statement makes a `TypeAliasType`, which is not the type it names when the program runs, so the rewrite is
kept to where that cannot show. It leaves alone:

- a name the module reads outside an annotation: passed to `get_args`, `isinstance`, or any other call, subscripted,
  called, subclassed, or assigned to another name. A read inside another alias this codemod rewrites, or inside a
  `type` statement, is not one, since neither is evaluated until asked for;
- a name in the annotations, quoted or not, of a function with a decorator or one the module names other than to call
  it, or of the fields of a class with a base or a decorator, but for the few decorators and bases known not to read
  them (`_FUNCTION_DECORATORS`, `_CLASS_DECORATORS`, `_BASES`). `singledispatch` and SQLAlchemy's `relationship` raise
  on a `TypeAliasType`, and pydantic writes another JSON schema for one;
- an `Annotated[...]` alias, whose metadata frameworks read at run time, and a subscript of anything else that is
  not the standard library's (`Table[Row]`, `np.ndarray[int]`), which may be no type at all. A project names its
  own generic types, and those of the libraries it uses, in its `extend-generics`, each as its module and its name
  there (`numpy.typing.NDArray`), and one the module imports from there is taken as well;
- a union that may be arithmetic on values: one with no `None`, no subscript, and no builtin type among its members;
- a `Union[...]` of one member, which is that member and no union;
- an alias with a quoted name as a member of a `Union[...]` or `Optional[...]`, at any depth. ruff's fix for those
  writes `str | "Text"`, which raises once the `type` statement's value is read;
- a generic alias, one that names a `TypeVar` the module declares, which a `type` statement spells another way;
- a name the module binds again, an `UPPER_CASE` name, which is a constant (`final-constants`), and an assignment
  nested in an `if`, `try`, or `with`.

It sees one module at a time. An alias another module reads at run time is rewritten all the same, and that reader
then reads its `__value__`.

Which names are aliases is decided from the stdlib's syntax tree, which is quick to build, and only for a module whose
text has a capitalised name assigned at the margin, so a module with none to rewrite is never parsed by libcst
(`Command.wants`).
"""

from __future__ import annotations

import ast
import re
from collections import defaultdict
from collections.abc import Collection, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, override

import libcst as cst

from brash.command import Command
from brash.final_constants import CONSTANT, DECLARES, Bindings, last_name

if TYPE_CHECKING:
    from brash.config import Config

#: What the text of a module with an alias to rewrite must hold: a capitalised name assigned at the margin.
ASSIGNED: Final = re.compile(r"^_*[A-Z]\w*[ \t]*=[^=]", re.MULTILINE)
#: The standard library's generic types, by the name each is subscripted under: the builtins and those of
#: `collections`, then of `collections.abc`, `contextlib` and `re`, then the names `typing` has for them.
GENERICS: Final = (
    frozenset({"dict", "frozenset", "list", "set", "tuple", "type"})
    | frozenset({"ChainMap", "Counter", "OrderedDict", "defaultdict", "deque"})
    | frozenset({"AsyncGenerator", "AsyncIterable", "AsyncIterator", "Awaitable", "Callable", "Collection"})
    | frozenset({"Container", "Coroutine", "Generator", "ItemsView", "Iterable", "Iterator", "KeysView", "Mapping"})
    | frozenset({"MutableMapping", "MutableSequence", "MutableSet", "Reversible", "Sequence", "Set", "ValuesView"})
    | frozenset({"AbstractAsyncContextManager", "AbstractContextManager", "Match", "Pattern"})
    | frozenset({"AbstractSet", "AsyncContextManager", "ContextManager", "DefaultDict", "Deque", "Dict", "FrozenSet"})
    | frozenset({"List", "Tuple", "Type"})
)
#: The subscripts taken as an alias, by the last name of what is subscripted: a `Literal` whatever it holds, and a
#: generic type of the standard library that holds types.
HEADS: Final = GENERICS | {"Literal"}
#: The subscripts ruff spells as a `|` union (UP007 and UP045), by the last name of what is subscripted.
UNIONS: Final = frozenset({"Optional", "Union"})
#: The builtin types whose presence in a union says it is a union of types, not arithmetic on values.
BUILTINS: Final = frozenset({"bool", "bytes", "complex", "dict", "float", "int", "list", "object", "set", "str"})
#: The decorators that read no annotation of the function they are given, by their last names.
_FUNCTION_DECORATORS: Final = frozenset(
    {"abstractmethod", "asynccontextmanager", "cache", "cached_property", "classmethod", "contextmanager", "fixture"}
    | {"getter", "lru_cache", "overload", "override", "property", "setter", "singledispatch", "singledispatchmethod"}
    | {"staticmethod", "wraps"},
)
#: The decorators and the bases that do nothing with the type of a class's field, by their last names.
_CLASS_DECORATORS: Final = frozenset({"dataclass", "final", "runtime_checkable", "total_ordering"})
_BASES: Final = frozenset({"ABC", "Generic", "NamedTuple", "Protocol", "TypedDict", "object"})
#: A name in a quoted annotation.
_WORD: Final = re.compile(r"\w+")
#: Who reads a name when it is not another alias: the program as it runs.
_RUNTIME: Final = ""


class TypeAliases(Command):
    """Rewrite every implicit type alias as a `type` statement."""

    DESCRIPTION = "Rewrite an implicit type alias (`Name = Literal[...]`) as a `type` statement."
    MINIMUM_PYTHON = (3, 12)

    @classmethod
    @override
    def wants(cls, source: str) -> bool:
        """Whether a module with this text has an alias to rewrite.

        Returns:
            True when it has one, or may have one and does not parse, which is then libcst's to report.
        """
        return _wants(source, ())

    @classmethod
    @override
    def wants_in(cls, source: str, config: Config) -> bool:
        """Whether a module with this text has an alias to rewrite, in a project with these settings.

        Returns:
            What `wants` says, with the project's `extend-generics` taken as the standard library's generics are.
        """
        return _wants(source, config.extend_generics)

    @override
    def transform_module_impl(self, tree: cst.Module) -> cst.Module:
        """Rewrite the module's aliases.

        Returns:
            The module rewritten, or as it was when it has no alias to rewrite.
        """
        names = aliases(tree.code, self.config.extend_generics)
        if not names:
            return tree
        body = [
            statement.with_changes(body=[_typed(small, names) for small in statement.body])
            if isinstance(statement, cst.SimpleStatementLine)
            else statement
            for statement in tree.body
        ]
        return tree.with_changes(body=body)


def aliases(source: str, generics: Collection[str] = ()) -> frozenset[str]:
    """The names of a module's implicit type aliases that can become `type` statements, from its text.

    Args:
        source: The module's text.
        generics: Generic types to take as the standard library's are, each as its module and its name there: a
            project's `extend-generics`.

    Returns:
        The names, each bound once in the module by the assignment to rewrite.

    Raises:
        SyntaxError: When the text is not Python.
    """
    module = ast.parse(source)
    known = _Known(frozenset(generics), _imports(module) if generics else {})
    bindings = Bindings()
    bindings.visit(module)
    variables = {
        name
        for statement in module.body
        if (assigned := _assigned(statement)) is not None
        and isinstance(assigned[1], ast.Call)
        and last_name(assigned[1].func) in DECLARES
        for name in [assigned[0]]
    }
    found = {
        name
        for statement in module.body
        if (assigned := _assigned(statement)) is not None
        and bindings.counts[assigned[0]] == 1
        and _is_alias(*assigned, known)
        and not variables & {node.id for node in ast.walk(assigned[1]) if isinstance(node, ast.Name)}
        for name in [assigned[0]]
    }
    if not found:
        return frozenset()
    readers = _Readers(found, _named_as_values(module))
    readers.visit(module)
    # An alias read at run time stays an assignment, and so reads the aliases it names at run time itself.
    kept = {_RUNTIME}
    while late := {name for name in found if readers.of[name] & kept}:
        found -= late
        kept |= late
    return frozenset(found)


class _Readers(ast.NodeVisitor):
    """Finds who reads each candidate: another candidate's value, or the program as it runs (`_RUNTIME`).

    A read in an annotation or a `type` statement is neither: nothing there needs the alias to be the type it names.
    The program reads the annotations of a function with a decorator or named as a value, and of the fields of a class
    with a base or a decorator, though, unless each is one known not to: `singledispatch`'s `register`, a pydantic or
    SQLAlchemy model.
    A name is taken as the module's wherever it is read, so a local of the same name only leaves an alias unwritten.
    """

    def __init__(self, candidates: set[str], named: AbstractSet[str]) -> None:
        self.of: defaultdict[str, set[str]] = defaultdict(set)
        self._candidates = candidates
        #: The names of the functions something may be given, and so read the annotations of.
        self._named = named
        #: Who reads the names being visited; None inside an annotation or a `type` statement.
        self._reader: str | None = _RUNTIME
        #: Who reads the parameters' annotations of the function being visited, and the fields' of the class.
        self._parameters: str | None = None
        self._fields: str | None = None
        #: How many functions and classes enclose the node being visited: 0 among the module's own statements.
        self._depth = 0

    @override
    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load) and node.id in self._candidates and self._reader is not None:
            self.of[node.id].add(self._reader)

    @override
    def visit_Assign(self, node: ast.Assign) -> None:
        assigned = None if self._depth else _assigned(node)
        if assigned is not None and assigned[0] in self._candidates:
            self._read_by(assigned[0], node.value)
        else:
            self.generic_visit(node)

    @override
    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        self._read_by(self._fields, node.annotation)
        if node.value is not None:
            self.visit(node.value)

    @override
    def visit_TypeAlias(self, node: ast.TypeAlias) -> None:
        self._read_by(None, node.value)

    @override
    def visit_arg(self, node: ast.arg) -> None:
        if node.annotation is not None:
            self._read_by(self._parameters, node.annotation)

    @override
    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._function(node)

    @override
    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._function(node)

    @override
    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        before, self._fields = self._fields, None if _keeps_to_itself(node) else _RUNTIME
        self._nested(node)
        self._fields = before

    def _function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        before = self._parameters, self._fields
        plain = node.name not in self._named and all(
            _last(decorator) in _FUNCTION_DECORATORS or _marks(decorator) for decorator in node.decorator_list
        )
        self._parameters, self._fields = None if plain else _RUNTIME, None
        if node.returns is not None:
            self._read_by(self._parameters, node.returns)
        returns, node.returns = node.returns, None
        self._nested(node)
        node.returns = returns
        self._parameters, self._fields = before

    def _nested(self, node: ast.AST) -> None:
        self._depth += 1
        self.generic_visit(node)
        self._depth -= 1

    def _read_by(self, reader: str | None, node: ast.expr) -> None:
        before, self._reader = self._reader, reader
        self.visit(node)
        if reader is not None:
            # What reads an annotation reads a quoted one too.
            for quoted in ast.walk(node):
                if isinstance(quoted, ast.Constant) and isinstance(quoted.value, str):
                    for name in self._candidates.intersection(_WORD.findall(quoted.value)):
                        self.of[name].add(reader)
        self._reader = before


def _named_as_values(module: ast.Module) -> frozenset[str]:
    """The names the module reads other than to call them, bare or as an attribute: `read` of `Depends(read)`.

    Returns:
        The names.
    """
    called = {id(node.func) for node in ast.walk(module) if isinstance(node, ast.Call)}
    return frozenset(
        node.id if isinstance(node, ast.Name) else node.attr
        for node in ast.walk(module)
        if isinstance(node, ast.Name | ast.Attribute) and isinstance(node.ctx, ast.Load) and id(node) not in called
    )


def _keeps_to_itself(node: ast.ClassDef) -> bool:
    """Whether nothing a class is given to reads its fields' annotations: its bases, their metaclass, its decorators.

    Returns:
        True when each is one of `_BASES` or `_CLASS_DECORATORS`, and it names no metaclass or other keyword.
    """
    bases = {last_name(base.value if isinstance(base, ast.Subscript) else base) for base in node.bases}
    return not node.keywords and bases <= _BASES and {_last(each) for each in node.decorator_list} <= _CLASS_DECORATORS


def _last(decorator: ast.expr) -> str | None:
    """The last name of a decorator, called or not: `dataclass` of `@dataclasses.dataclass(frozen=True)`.

    Returns:
        The name, or None for a decorator that is no name.
    """
    return last_name(decorator.func if isinstance(decorator, ast.Call) else decorator)


def _marks(decorator: ast.expr) -> bool:
    """Whether a decorator is one of pytest's marks, `pytest.mark.parametrize(...)`.

    Returns:
        True for one.
    """
    return _dotted(decorator.func if isinstance(decorator, ast.Call) else decorator)[:2] == ["pytest", "mark"]


def _wants(source: str, generics: Collection[str]) -> bool:
    """Whether a module with this text has an alias to rewrite, with those generics beside the standard library's.

    Returns:
        True when it has one, or may have one and does not parse.
    """
    if not ASSIGNED.search(source):
        return False
    try:
        return bool(aliases(source, generics))
    except SyntaxError:
        return True


def _assigned(statement: ast.stmt) -> tuple[str, ast.expr] | None:
    """The name a statement assigns and its value, when it is a plain assignment to one name.

    Returns:
        The two, or None for any other statement.
    """
    match statement:
        case ast.Assign(targets=[ast.Name(id=name)], value=value):
            return name, value
        case _:
            return None


@dataclass(frozen=True)
class _Origin:
    """What an import binds a name to."""

    #: The module, or the module and the name there, dotted: `numpy.typing` for `import numpy.typing as npt`.
    path: str
    #: Whether the import is relative, so that the path is only the end of the module's own.
    relative: bool


@dataclass(frozen=True)
class _Known:
    """The generic types a project names, and what tells one in a module."""

    #: Each as its module and its name there: the project's `extend-generics`.
    generics: frozenset[str]
    #: What each name the module imports is bound to; a name imported from two places is not here.
    imports: Mapping[str, _Origin]

    def holds(self, head: ast.expr) -> bool:
        """Whether what is subscripted is one of the generic types, reached through the module's imports.

        A relative import gives only the end of a module's path, so `from .tables import Table` is
        `app.tables.Table` and any other `tables.Table`.

        Returns:
            True when it is one; False for a name the module does not import.
        """
        parts = _dotted(head)
        origin = self.imports.get(parts[0]) if parts else None
        if origin is None:
            return False
        path = ".".join([origin.path, *parts[1:]])
        if origin.relative:
            return any(f".{generic}".endswith(f".{path}") for generic in self.generics)
        return path in self.generics


def _imports(module: ast.Module) -> dict[str, _Origin]:
    """What each name a module imports is bound to, wherever in it the import is.

    Returns:
        The origins by name, but for a name two imports bind to different things, and what a `*` brings.
    """
    found: dict[str, set[_Origin]] = defaultdict(set)
    for node in ast.walk(module):
        match node:
            case ast.Import(names=names):
                for alias in names:
                    # `import a.b` binds `a`; `import a.b as c` binds `c` to `a.b`.
                    path = alias.name if alias.asname else alias.name.partition(".")[0]
                    found[alias.asname or path].add(_Origin(path, relative=False))
            case ast.ImportFrom(module=source, names=names, level=level):
                for alias in names:
                    path = ".".join(part for part in (source, alias.name) if part)
                    found[alias.asname or alias.name].add(_Origin(path, relative=level > 0))
            case _:
                pass
    return {name: origin for name, (origin, *others) in found.items() if not others and name != "*"}


def _dotted(expression: ast.expr) -> list[str]:
    """The names of a dotted one, in order: `np`, `typing`, `NDArray` of `np.typing.NDArray`.

    Returns:
        The names, or none for an expression that is not a dotted name.
    """
    match expression:
        case ast.Name(id=name):
            return [name]
        case ast.Attribute(value=value, attr=name) if parts := _dotted(value):
            return [*parts, name]
        case _:
            return []


def _is_alias(name: str, value: ast.expr, known: _Known) -> bool:
    """Whether an assignment reads as a type alias this codemod rewrites, with the generics a project names.

    Returns:
        True for a `CamelCase` name given a `Literal`, a standard generic type, or a union that is one of types,
        spelled with `|`, `Union[...]`, or `Optional[...]`.
    """
    if not name.lstrip("_")[:1].isupper() or CONSTANT.fullmatch(name) or _quotes_a_union_member(value):
        return False
    match value:
        case ast.Subscript(value=head, slice=inner) if last_name(head) in UNIONS:
            # `Union[X]` is `X`, which may be a class the module calls, and a type checker rejects it as an alias.
            return (last_name(head) == "Optional" or isinstance(inner, ast.Tuple)) and _is_type(value)
        case ast.Subscript(value=head):
            return (last_name(head) in HEADS or known.holds(head)) and _is_type(value)
        case ast.BinOp(op=ast.BitOr()):
            return _is_type(value) and any(_marks_a_union(member) for member in _members(value))
        case _:
            return False


def _quotes_a_union_member(value: ast.expr) -> bool:
    """Whether a `Union[...]` or `Optional[...]` anywhere in an expression has a quoted name as a member.

    Returns:
        True when one has: `Union[str, "Text"]`, but not `Union[str, list["Text"]]`.
    """
    return any(
        isinstance(member, ast.Constant) and isinstance(member.value, str)
        for node in ast.walk(value)
        if isinstance(node, ast.Subscript) and last_name(node.value) in UNIONS
        for member in (node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice])
    )


def _members(union: ast.expr) -> list[ast.expr]:
    """The members of a union, `A | B | C`, however it nests.

    Returns:
        The members in order; the expression itself when it is no union.
    """
    match union:
        case ast.BinOp(left=left, op=ast.BitOr(), right=right):
            return [*_members(left), *_members(right)]
        case _:
            return [union]


def _marks_a_union(member: ast.expr) -> bool:
    """Whether a union's member can only be a type: `None`, a subscript, or a builtin type.

    Returns:
        True when it can; False for a name that may as well be a flag.
    """
    match member:
        case ast.Constant(value=None) | ast.Subscript():
            return True
        case ast.Name(id=name):
            return name in BUILTINS
        case _:
            return False


def _is_type(expression: ast.expr) -> bool:
    """Whether an expression is spelled as a type: names, subscripts of them, `None`, and unions of those.

    Returns:
        True when every part of it is.
    """
    match expression:
        case ast.Name() | ast.Constant(value=None | str()):
            return True
        case ast.Attribute(value=value):
            return _is_type(value)
        case ast.BinOp(left=left, op=ast.BitOr(), right=right):
            return _is_type(left) and _is_type(right)
        case ast.Subscript(value=head, slice=inner):
            if last_name(head) == "Literal":
                return True
            arguments = inner.elts if isinstance(inner, ast.Tuple) else [inner]
            return _is_type(head) and all(_is_argument(argument) for argument in arguments)
        case _:
            return False


def _is_argument(expression: ast.expr) -> bool:
    """Whether an expression can stand inside a type's brackets: a type, `...`, or a `Callable`'s list of them.

    Returns:
        True when it can.
    """
    match expression:
        case ast.Constant(value=value) if value is ...:
            return True
        case ast.List(elts=parameters):
            return all(_is_type(parameter) for parameter in parameters)
        case _:
            return _is_type(expression)


def _typed(small: cst.BaseSmallStatement, names: AbstractSet[str]) -> cst.BaseSmallStatement:
    """Rewrite a statement as a `type` statement when it assigns one of `names`.

    Returns:
        The statement rewritten, or as it was.
    """
    match small:
        case cst.Assign(targets=[cst.AssignTarget(target=cst.Name(value=name) as target)]) if name in names:
            return cst.TypeAlias(target, small.value, semicolon=small.semicolon)
        case _:
            return small
