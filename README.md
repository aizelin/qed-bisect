<div align="center">

# qed-bisect

[Français](README.fr.md) · **English**

**Find the proof step that makes a Rocq `Qed` slow.**<br/>
And tell it apart from tactics that are merely slow.

[![CI](https://github.com/aizelin/qed-bisect/actions/workflows/ci.yml/badge.svg)](https://github.com/aizelin/qed-bisect/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/aizelin/qed-bisect?color=283272)](https://github.com/aizelin/qed-bisect/releases)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-283272)](pyproject.toml)
![Python dependencies: none](https://img.shields.io/badge/python%20dependencies-none-2e7d32)

[At a glance](#at-a-glance) · [Installation](#installation) · [Quick start](#quick-start) · [How it works](#how-it-works) · [Usage](#usage) · [Limits](#limits) · [Tests and measured cases](#tests-and-measured-cases) · [Contributing](#contributing)

</div>

---

## At a glance

A slow `Qed` is the [Rocq](https://rocq-prover.org/) kernel re-checking the proof term. The tactic script may have been
fast: a `simpl`, `change` or `exact_no_check` can leave a conversion that only the kernel pays for. The Rocq wiki
([Troubleshooting](https://github.com/rocq-prover/rocq/wiki/Troubleshooting)) describes a manual search: cut the
proof, close the rest, time `Qed`. `qed-bisect` automates that search.

<p align="center">
  <img alt="qed-bisect cuts a slow Rocq proof into steps, closes the rest after step k with a local axiom, times the Qed and searches over k; on the shipped example, step 2 adds 2.40 seconds and step 4 adds 1.87 seconds" src="docs/img/how-it-works.en.svg" width="640">
</p>

- Locates the steps where the `Qed` time jumps, with re-measurement around each jump.
- Reports slow tactics separately, from one tactics-only run.
- Every probe runs in its own process group, with a timeout and an optional memory limit.
- A single Python file, standard library only.

## Requirements

- Linux, or WSL on Windows (process groups; `--max-rss-mb` reads `/proc`).
- Python 3.9 or later.
- Rocq (the `rocq` command; tested with Rocq 9.2). The dependencies of the file must already be compiled.

## Installation

```sh
pipx install git+https://github.com/aizelin/qed-bisect@v0.1.0
# or, in a virtual environment:
python -m pip install git+https://github.com/aizelin/qed-bisect@v0.1.0
```

This installs the `qed-bisect` command. The tool is also usable without installation:
`python3 qed_bisect.py ...`.

## Quick start

On `cases/two_jumps.v`, where two steps use `exact_no_check` to leave a Fibonacci computation to the kernel:

```console
$ qed-bisect cases/two_jumps.v two
cases/two_jumps.v: lemma two, 7 steps
probes: 11

Qed (full proof): 4.20s [ok]   Qed baseline (all goals cheated): 0.00s   tactics total: 0.00s

 step  line  tactic_s  qed_before  qed_after  note
    1    12    0.00    0.00    0.00  split.
    2    13    0.00    0.00    2.40  { (* QB-EXPECT: exact_no_check *) exact_no_check (eq_refl 12  <== KERNEL-SLOW STEP (Qed +2.40s)
    3    15    0.00    2.40    2.46  split.
    4    16    0.00    2.46    4.33  { exact_no_check (eq_refl 75025). }  <== KERNEL-SLOW STEP (Qed +1.87s)
    7    19    0.00       .    4.20  exact I.

Verdict: step 2 (line 13) adds 2.40s to the Qed [0.00s -> 2.40s]: { (* QB-EXPECT: exact_no_check *) exact_no_check (eq_refl 121393). }
Verdict: step 4 (line 16) adds 1.87s to the Qed [2.46s -> 4.33s]: { exact_no_check (eq_refl 75025). }
```

In a project, pass the Rocq options after `--`:

```sh
qed-bisect src/Foo.v my_lemma --timeout 900 --max-rss-mb 16000 -- -Q src Foo
```

## How it works

1. Split the proof into steps (bullets and braces are glued to their tactic).
2. For a prefix of *k* steps, close the remaining goals with a local axiom (`all: exact (qb_cheat _)`, plus the
   bullets and braces still open) and compile up to `Qed`. The `Qed` time is read from `-time-file`.
3. Search over *k* for the steps where the `Qed` time jumps (halving the remaining excess each round), and
   re-measure the two probes around a jump (minimum of two runs).
4. One extra run ending in `Admitted` (no kernel check) gives the time of each tactic.

Times are user CPU time: the wall clock is too noisy on a shared machine. Only the part of the file up to the
target `Qed` is compiled, in the file's directory, as temporary `qbprobe_*` files that are removed afterwards.

## Usage

```
qed-bisect FILE.v LEMMA [options] [-- rocq options]
```

| Option | Meaning |
|---|---|
| `--rocq CMD` | compiler command (default: `rocq c`) |
| `--timeout S` | seconds per probe (default 600); the probe's process group is killed beyond it |
| `--max-rss-mb N` | kill a probe above this resident memory (Linux) |
| `--min-excess S` | ignore `Qed` jumps below this many seconds (default 0.3) |
| `--scan` | probe every step (linear) instead of searching |
| `--no-confirm` | do not re-measure the two probes around a jump |
| `--max-probes N` | probe budget of the search (default 60) |
| `--profile JSON` | also write `-profile JSON` for the tactics-only run |
| `--json PATH` | write the report as JSON |
| `--full` | print every step, not only the notable ones |
| `-v`, `--verbose` | print each probe |
| `--version` | print the version and exit |

Exit status: **0** report printed, **2** bad input (missing file, unknown lemma, proof that does not compile).

## Limits

- Tactic proofs `Lemma ... . Proof. ... Qed.` (or `Defined`); not `Next Obligation`, not nested lemmas.
- Goal selectors on braces (`2: {`) are not understood.
- A step is blamed for the jump it causes: a cost spread over many steps is reported as such.
- Kernel timings can be non-monotone (sharing of repeated terms between steps).

## Tests and measured cases

```sh
python -m unittest -v tests.test_qed_bisect
```

The parser and command-line tests run anywhere; the end-to-end tests need `rocq` on `PATH` (about 1–2 minutes) and
are skipped without it. They run the five cases of `cases/` (Rocq 9.2, `fib 26` evaluated by the kernel takes
about 2.4 s of CPU):

| Case | What | Tactic time of the culprit | `Qed` jump | Result |
|---|---|---|---|---|
| `no_check_conv` | `exact_no_check (eq_refl ...)` | 0.01 s | 0 → 2.85 s | step found |
| `opaque_bypass` | `Opaque` blocks tactics, not the kernel | 0.00 s | 0 → 2.30 s, then +2.64 s | both steps found |
| `nested_structure` | culprit in `{ - + }` nesting, slow `idtac` loop elsewhere | 0.00 s | 0 → 2.45 s | step found |
| `two_jumps` | two kernel-slow steps of different cost | 0.00 s | 0 → 2.40 s, then +1.87 s | both steps found |
| `slow_tactic_only` | control: 0.79 s tactic, trivial `Qed` | 0.79 s | none | "the Qed is not slow" |

Continuous integration runs the whole suite in the `rocq/rocq-prover:9.2` container.

## Related work

`coq-tools` minimises bug reports, and the UniMath wiki page "My proof is slow" describes the same manual method as
the Rocq wiki. No other tool automating the search is known to the authors.

## See also

[rocq-buildspeed](https://github.com/aizelin/rocq-buildspeed) shows where the time of a whole build goes, and
[rocq-ledger](https://github.com/aizelin/rocq-ledger) skips rebuilds that are not needed.

## Contributing

Bug reports, slow proofs that the tool gets wrong, and patches are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md)
and the [Code of Conduct](CODE_OF_CONDUCT.md). Report security problems privately, as described in
[SECURITY.md](SECURITY.md).

## Citation

If you use this tool in academic work, please cite it with the metadata in [CITATION.cff](CITATION.cff).

## License

Licensed under the [Apache License, Version 2.0](LICENSE). See [NOTICE](NOTICE).
