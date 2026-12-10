# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-10

First public release.

### Added

- Search over proof prefixes (remaining goals closed by a local axiom) for the steps where the `Qed` kernel time jumps, with re-measurement around each jump.
- Tactics-only run (`Admitted`) that gives the time of each tactic, so slow tactics and slow kernel checks are reported separately.
- Per-probe timeout and memory limit (`--timeout`, `--max-rss-mb`), `--scan`, `--profile`, `--json`, `--full`, `--min-excess`, `--rocq`.
- Five measured cases in `cases/` and a test suite (parser tests run without Rocq).
- Packaging (`pyproject.toml`, `qed-bisect` console command, `--version`), continuous integration, contribution guide,
  code of conduct, security policy and citation metadata.

[Unreleased]: https://github.com/aizelin/qed-bisect/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/aizelin/qed-bisect/releases/tag/v0.1.0
