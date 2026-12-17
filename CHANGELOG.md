# Changelog

Every change a user of the package can see, by release. AGENTS.md says how to add an entry and how a release is cut.
Releases up to 0.3.1 have no section here: their tags and the commit history record them.

## 0.4.0 (2026-12-17)

### Added

- `brash.testing`, the Markdown case reader brash's own tests use, for testing a project's own codemods
  ([#38](https://github.com/eddieland/brash/pull/38)).
- Each file rewritten, and each diff `--check` prints, names the codemods that changed it
  ([#37](https://github.com/eddieland/brash/pull/37)).

### Fixed

- A codemod that writes code that does not parse leaves the file as it was, and the error names the codemod
  ([#36](https://github.com/eddieland/brash/pull/36)).
