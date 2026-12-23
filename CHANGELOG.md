# Changelog

Every change a user of the package can see, by release. AGENTS.md says how to add an entry and how a release is cut.
Releases up to 0.3.1 have no section here: their tags and the commit history record them.

## 0.5.1 (unreleased)

### Fixed

- `general-params` and `explicit-override` leave alone a parameter or a method above the module's own import of the
  name they would write there, where the module rewritten failed with a `NameError`
  ([#62](https://github.com/eddieland/brash/pull/62)).
- An import a codemod of brash's own adds goes below a docstring of several strings, and below a `__future__` import or
  a docstring that shares its line, where it went above and the module lost its docstring or no longer compiled. A
  constant on such a line is left alone ([#63](https://github.com/eddieland/brash/pull/63)).
- A file is left as it was, and reported, when a codemod writes a character the encoding the file declares does not
  have, where it was emptied and the files after it were not written
  ([#64](https://github.com/eddieland/brash/pull/64)).
- A module with a `match` statement can be rewritten, where every codemod failed on it since 0.5.0
  ([#65](https://github.com/eddieland/brash/pull/65)).
- `doc-comments` leaves alone a script's inline metadata (`# /// script`), which no tool read once rewritten, and
  directives to flake8 and Cython ([#66](https://github.com/eddieland/brash/pull/66)).
- `final-constants` leaves alone a module that binds `Final` to anything but `typing`'s, where the import it added took
  the name over ([#67](https://github.com/eddieland/brash/pull/67)).
- `brash -` writes the module as UTF-8 whatever the locale, where an editor got other bytes than it gave when stdout had
  another encoding ([#67](https://github.com/eddieland/brash/pull/67)).
- `type-aliases` leaves alone an alias in annotations the program may read as it runs: those of a function with a
  decorator or named as a value, and of the fields of a class with a base or a decorator, but for a few known not to
  read them. `singledispatch` and SQLAlchemy raised on it, and pydantic wrote another JSON schema
  ([#67](https://github.com/eddieland/brash/pull/67)).

## 0.5.0 (2026-12-22)

### Added

- `brash -` rewrites one module read from stdin onto stdout, for an editor's format-on-save, and `--stdin-filename`
  says which file it is, for the project's `exclude` and `per-file-ignores`
  ([#57](https://github.com/eddieland/brash/pull/57)).
- A `# brash: ignore[name, ...]` comment keeps one statement out of the codemods it names, or out of every one when
  it names none, for brash's own codemods and a project's ([#58](https://github.com/eddieland/brash/pull/58)).

### Fixed

- A file rewritten keeps its line endings and the encoding it declares, where it was written back with the
  platform's line endings, and a file that declares an encoding other than UTF-8 could not be read
  ([#56](https://github.com/eddieland/brash/pull/56)).

## 0.4.0 (2026-12-17)

### Added

- `brash.testing`, the Markdown case reader brash's own tests use, for testing a project's own codemods
  ([#38](https://github.com/eddieland/brash/pull/38)).
- Each file rewritten, and each diff `--check` prints, names the codemods that changed it
  ([#37](https://github.com/eddieland/brash/pull/37)).

### Fixed

- A codemod that writes code that does not parse leaves the file as it was, and the error names the codemod
  ([#36](https://github.com/eddieland/brash/pull/36)).
