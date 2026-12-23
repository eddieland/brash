# `type-aliases`

Each case is a module's text. Under Rewritten, a case is the text before and the text after; under Left alone, text
the codemod does not change. `test_type_aliases.py` runs them.

## Rewritten

### Literal

```python
Outcome = Literal["packed", "skipped"]
```

```python
type Outcome = Literal["packed", "skipped"]
```

### Private and dotted

```python
_Kind = typing.Literal[1, 2]
```

```python
type _Kind = typing.Literal[1, 2]
```

### Tuple

```python
Unit = tuple[str, str | None]
```

```python
type Unit = tuple[str, str | None]
```

### Tuple of any length

```python
Many = tuple[int, ...]
```

```python
type Many = tuple[int, ...]
```

### Callable

```python
Endpoint = Callable[[str], 'Reply']
```

```python
type Endpoint = Callable[[str], 'Reply']
```

### Builtin generic

```python
Index = dict[str, int]
Rows = list[Row]
Names = frozenset[str]
Kind = type[Row]
```

```python
type Index = dict[str, int]
type Rows = list[Row]
type Names = frozenset[str]
type Kind = type[Row]
```

### Generic of the standard library

```python
Lookup = Mapping[str, "Row"]
Stream = collections.abc.AsyncIterator[bytes]
Groups = defaultdict[str, list[Row]]
Found = re.Match[str]
```

```python
type Lookup = Mapping[str, "Row"]
type Stream = collections.abc.AsyncIterator[bytes]
type Groups = defaultdict[str, list[Row]]
type Found = re.Match[str]
```

### Generic under its typing name

```python
Index = Dict[str, List[int]]
Pair = typing.Tuple[str, int]
```

```python
type Index = Dict[str, List[int]]
type Pair = typing.Tuple[str, int]
```

### Union of builtins

```python
Value = int | str | None
```

```python
type Value = int | str | None
```

### Union with none

```python
Found = Row | None
```

```python
type Found = Row | None
```

### Union with a subscript

```python
Rows = Row | list[Row]
```

```python
type Rows = Row | list[Row]
```

### Union subscript

```python
StrPath = Union[str, os.PathLike[str]]
```

```python
type StrPath = Union[str, os.PathLike[str]]
```

### Optional

```python
NoneStr = Optional[str]
```

```python
type NoneStr = Optional[str]
```

### Dotted union and optional

```python
Value = typing.Union[int, bytes, None]
Found = t.Optional[Value]
```

```python
type Value = typing.Union[int, bytes, None]
type Found = t.Optional[Value]
```

### Union of unions

```python
Key = Union[str, Optional[int], list["Row"]]
```

```python
type Key = Union[str, Optional[int], list["Row"]]
```

### Union and optional of literals

```python
Mode = Union[Literal["r", "w"], Literal["a"]]
Maybe = Optional[Literal["on", "off"]]
```

```python
type Mode = Union[Literal["r", "w"], Literal["a"]]
type Maybe = Optional[Literal["on", "off"]]
```

### Keeps comments and layout

```python
"""Doc."""

#: What it is.
Unit = tuple[
    str,  # one
    int,
]  # why
```

```python
"""Doc."""

#: What it is.
type Unit = tuple[
    str,  # one
    int,
]  # why
```

### One line

```python
Unit = tuple[int]; Pair = tuple[str]
```

```python
type Unit = tuple[int]; type Pair = tuple[str]
```

### Read in annotations

```python
Unit = tuple[str, int]


def f(unit: Unit, *more: Unit, key: Unit) -> list[Unit]:
    found: dict[str, Unit] = {}
    return [unit, *more, key, *found.values()]
```

```python
type Unit = tuple[str, int]


def f(unit: Unit, *more: Unit, key: Unit) -> list[Unit]:
    found: dict[str, Unit] = {}
    return [unit, *more, key, *found.values()]
```

### Annotates a field or a method that nothing reads as the program runs

```python
Unit = tuple[str, int]


@dataclass(frozen=True)
class Row:
    unit: Unit

    @property
    def first(self) -> Unit: ...


@pytest.mark.parametrize("unit", [])
def test_unit(unit: Unit) -> None: ...
```

```python
type Unit = tuple[str, int]


@dataclass(frozen=True)
class Row:
    unit: Unit

    @property
    def first(self) -> Unit: ...


@pytest.mark.parametrize("unit", [])
def test_unit(unit: Unit) -> None: ...
```

### Read by another alias

```python
Unit = tuple[str, int]
Units = tuple[Unit, ...]
type Found = Unit | None
```

```python
type Unit = tuple[str, int]
type Units = tuple[Unit, ...]
type Found = Unit | None
```

### Quoted name inside a member of a union

```python
Rows = tuple[Union[int, list["Row"]], ...]
```

```python
type Rows = tuple[Union[int, list["Row"]], ...]
```

### Beside one read at run time

```python
Kind = Literal[1, 2]
Unit = tuple[str, int]
print(Kind)
```

```python
Kind = Literal[1, 2]
type Unit = tuple[str, int]
print(Kind)
```

## Left alone

### Passed to get args

```python
Kind = Literal[1, 2]
KINDS = get_args(Kind)
```

### Read in a function

```python
Kind = Literal[1, 2]


def f(x: object) -> bool:
    return x in args(Kind)
```

### Isinstance

```python
Unit = tuple[str, int]


def f(x: object) -> bool:
    return isinstance(x, Unit)
```

### Called

```python
Unit = tuple[str, int]
EMPTY = Unit(('', 0))
```

### Subclassed

```python
Unit = tuple[str, int]


class Named(Unit):
    pass
```

### Subscripted at run time

```python
Unit = tuple[str, int]
ADAPTER = TypeAdapter(list[Unit])
```

### Read by an alias left alone

```python
Kind = Literal[1, 2]
Field = Annotated[Kind, 'which']
```

### Read by an alias read at run time

```python
Kind = Literal[1, 2]
Kinds = tuple[Kind, ...]
print(Kinds)
```

### Annotated

```python
Key = Annotated[str, Field(description='A key.')]
```

### Dependency

```python
Dep = Annotated[Options, Depends(options)]
```

### Another subscript

```python
Rows = Table[Row]
Grid = np.ndarray[int]
Cell = sheet.cells["Cell"]
```

### Standard generic that holds no type

```python
First = list[0]
Width = dict[str, 1 + 2]
```

### Standard generic read at run time

```python
Index = dict[str, int]
Rows = list[Row]
EMPTY = Index()


def f(x: object) -> Rows:
    return cast(Rows, x)
```

### Union that may be of values

```python
Both = Color.RED | Color.BLUE
Either = Left | Right
```

### Quoted member of a union

```python
Highlighter = Callable[[Union[str, "Text"]], "Text"]
Found = tuple[Optional["Row"], int]
Rows = Row | typing.Optional['Row']
```

### Quoted member of a union alias

```python
Mixed = Union[Literal["r"], "Text"]
Node = Union["Node", int]
Found = Optional["Row"]
```

### Union of one member

```python
Row = Union[records.Run]
Mode = Union[Literal["r"]]
```

### Union or optional read at run time

```python
NoneStr = Optional[str]
StrPath = Union[str, os.PathLike[str]]
ADAPTER = TypeAdapter(NoneStr)


def f(x: object) -> bool:
    return isinstance(x, get_args(StrPath))
```

### Union that is not of types

```python
Count = Union[int, 3]
Maybe = Optional[1 + 2]
```

### Not a type expression

```python
Total = int | 3
Span = tuple[int, 1 + 2]
```

### A class used as a value

```python
Row = records.Run
Make = make_row
```

### Generic

```python
from typing import TypeVar

T = TypeVar('T')
Pair = tuple[T, T]
```

### New type

```python
UserId = NewType('UserId', int)
```

### Namedtuple

```python
Point = namedtuple('Point', ['x', 'y'])
```

### Explicit type alias

```python
Unit: TypeAlias = tuple[str, int]
```

### Type statement already

```python
type Unit = tuple[str, int]
```

### Upper case

```python
UNIT = tuple[str, int]
T = tuple[int]
```

### Lowercase

```python
unit = tuple[str, int]
```

### Assigned twice

```python
Unit = tuple[str, int]
Unit = tuple[str, str]
```

### Chained

```python
Unit = Other = tuple[str, int]
```

### Nested

```python
import sys

if sys.platform == 'darwin':
    Unit = tuple[str, int]
else:
    Unit = tuple[str]
```

### Not module

```python
class C:
    Unit = tuple[str, int]


def f() -> None:
    Unit = tuple[str]
```

### Annotates a function its decorator registers

```python
Number = Union[int, float]


@show.register
def _(value: Number) -> str: ...
```

### Annotates what a decorated function returns

```python
Reply = dict[str, int]


@app.get("/")
def read() -> Reply: ...
```

### Annotates a model's field

```python
Name = str | None


class User(BaseModel):
    name: Name
```

### Annotates a mapped relationship

```python
Children = list["Child"]


class Parent(Base):
    children: Mapped[Children] = relationship()
```

### Named by an alias a model's field reads

```python
Name = str | None
Names = dict[str, Name]


class User(BaseModel):
    names: Names
```

### Annotates a model's field, quoted

```python
Name = str | None


class User(BaseModel):
    name: "Name"
    names: list["Name"]
```

### Annotates a function the module names other than to call it

```python
Reply = dict[str, int]


def read() -> Reply: ...


app.add_api_route("/", read)
```
