# `# brash: ignore`

Each case is a module's text, run through every codemod brash has, `explicit-override` among them. Under Rewritten, a
case is the text before and the text after; under Left alone, text no codemod changes. `test_ignores.py` runs them.

## Rewritten

### A comment at the end of a statement's line

One constant keeps its line as it is, and the other is annotated as ever.

```python
LIMIT = 3  # brash: ignore[final-constants]
RETRIES = 5
```

```python
from typing import Final

LIMIT = 3  # brash: ignore[final-constants]
RETRIES: Final = 5
```

### A comment on the line above

```python
RETRIES = 5
# brash: ignore[final-constants]
LIMIT = 3
```

```python
from typing import Final

RETRIES: Final = 5
# brash: ignore[final-constants]
LIMIT = 3
```

### One that names no codemod keeps every one off

`doc-comments` leaves the comment above `LIMIT` as it is, and annotates the one above `RETRIES`.

```python
"""Limits."""

# How many times.
RETRIES = 5
# How many at once.
LIMIT = 3  # brash: ignore
```

```python
"""Limits."""
from typing import Final

#: How many times.
RETRIES: Final = 5
# How many at once.
LIMIT = 3  # brash: ignore
```

### One that names another codemod keeps only that one off

```python
"""Limits."""

# How many at once.
LIMIT = 3  # brash: ignore[doc-comments]
```

```python
"""Limits."""
from typing import Final

# How many at once.
LIMIT: Final = 3  # brash: ignore[doc-comments]
```

### Above a function, every parameter of it

```python
# brash: ignore[general-params]
def total(costs: list[float]) -> float:
    return sum(costs)


def count(items: list[int]) -> int:
    return len(items)
```

```python
from collections.abc import Collection

# brash: ignore[general-params]
def total(costs: list[float]) -> float:
    return sum(costs)


def count(items: Collection[int]) -> int:
    return len(items)
```

### At the end of a function's header

```python
def total(costs: list[float]) -> float:  # brash: ignore[general-params]
    return sum(costs)


def count(items: list[int]) -> int:
    return len(items)
```

```python
from collections.abc import Collection

def total(costs: list[float]) -> float:  # brash: ignore[general-params]
    return sum(costs)


def count(items: Collection[int]) -> int:
    return len(items)
```

### Below a function's decorators

```python
class Totals:
    @staticmethod
    # brash: ignore[general-params]
    def total(costs: list[float]) -> float:
        return sum(costs)

    @staticmethod
    def count(items: list[int]) -> int:
        return len(items)
```

```python
from collections.abc import Collection

class Totals:
    @staticmethod
    # brash: ignore[general-params]
    def total(costs: list[float]) -> float:
        return sum(costs)

    @staticmethod
    def count(items: Collection[int]) -> int:
        return len(items)
```

### A statement inside a function

```python
def names() -> list[str]:
    found = []  # brash: ignore[empty-collections]
    return found


def ages() -> list[int]:
    found = []
    return found
```

```python
def names() -> list[str]:
    found = []  # brash: ignore[empty-collections]
    return found


def ages() -> list[int]:
    found: list[int] = []
    return found
```

### A type alias

```python
Pair = tuple[int, int]  # brash: ignore[type-aliases]
Triple = tuple[int, int, int]
```

```python
Pair = tuple[int, int]  # brash: ignore[type-aliases]
type Triple = tuple[int, int, int]
```

### A method

```python
class Base:
    def run(self) -> None: ...


class Child(Base):
    def run(self) -> None: ...  # brash: ignore[explicit-override]


class Other(Base):
    def run(self) -> None: ...
```

```python
from typing import override

class Base:
    def run(self) -> None: ...


class Child(Base):
    def run(self) -> None: ...  # brash: ignore[explicit-override]


class Other(Base):
    @override
    def run(self) -> None: ...
```

## Left alone

### Beside a match statement

```python
import sys

LIMIT = 3
match sys.platform:
    case "linux":
        pass
```

```python
import sys
from typing import Final

LIMIT: Final = 3
match sys.platform:
    case "linux":
        pass
```

### At the end of a match statement's header

```python
import sys

match sys.platform:  # brash: ignore
    case "linux":

        def total(costs: list[float]) -> float:
            return sum(costs)


def least(costs: list[float]) -> float:
    return min(sorted(costs))
```

```python
import sys
from collections.abc import Iterable

match sys.platform:  # brash: ignore
    case "linux":

        def total(costs: list[float]) -> float:
            return sum(costs)


def least(costs: Iterable[float]) -> float:
    return min(sorted(costs))
```

### Alone in a module, with no import added

```python
LIMIT = 3  # brash: ignore[final-constants]
```

### Alone in a module, on the line above

```python
# brash: ignore[final-constants]
LIMIT = 3
```

### Several codemods named

```python
# What the limit is.
LIMIT = 3  # brash: ignore[doc-comments, final-constants]
```
