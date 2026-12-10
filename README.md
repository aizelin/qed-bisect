# qed-bisect

Find the proof step that makes a Rocq `Qed` slow, and tell it apart from tactics that are merely slow.

A slow `Qed` is the kernel re-checking the proof term. The tactic script may have been fast: a
`simpl`, `change` or `exact_no_check` can leave a conversion that only the kernel pays for. The
Rocq wiki ([Troubleshooting](https://github.com/rocq-prover/rocq/wiki/Troubleshooting)) describes
only a manual search: cut the proof, close the rest, time `Qed`. A search of the web (Dec 2026) found
no tool that does this: `coq-tools` minimises bug reports, and the UniMath wiki page "My proof is
slow" describes the same manual method.

## How it works

1. Split the proof into steps (bullets and braces are glued to their tactic).
2. For a prefix of *k* steps, close the remaining goals with a local axiom
   (`all: exact (qb_cheat _)`, plus the bullets/braces still open) and compile up to `Qed`.
   The `Qed` time is read from `-time-file`.
3. Search over *k* for the steps where the `Qed` time jumps (halving the remaining excess each
   round), and re-measure the two probes around a jump (minimum of two runs).
4. One extra run ending in `Admitted` (no kernel check) gives the time of each tactic.

Output: a table of steps with tactic time and `Qed` time before/after, the faulty step(s), and
the slow tactics listed separately. Times are user CPU time (the wall clock is too noisy on a
shared machine). Every probe runs in its own process group and is SIGKILLed on timeout
(`--timeout`, default 600 s) or above `--max-rss-mb`; no `ulimit`.

## Usage (Linux / WSL, Python 3, standard library only)

```
python3 qed_bisect.py FILE.v LEMMA [options] [-- rocq options]
python3 qed_bisect.py src/Foo.v my_lemma --timeout 900 --max-rss-mb 16000 -- -Q src Foo
```

Options: `--scan` (probe every step), `--profile out.json` (`-profile` for the tactics-only run),
`--json out.json`, `--full`, `--min-excess S`, `--rocq "rocq c"`. Dependencies of `FILE.v` must
already be compiled; only the part up to the target `Qed` is rebuilt, in the file's directory
(temporary `qbprobe_*` files, removed afterwards).

## Limits

* Tactic proofs `Lemma … . Proof. … Qed.` (or `Defined`); not `Next Obligation`, not nested `Lemma`.
* Goal selectors on braces (`2: {`) are not understood.
* A step is blamed for the jump it causes: a cost that is spread over many steps is reported as such.
* Kernel timings can be non-monotone (kernel caching, sharing of repeated terms); see `two_jumps`.

## Tests and measured cases

`python3 -m unittest tests.test_qed_bisect` (needs `rocq` on `PATH`; ~2 min). Cases in `cases/`
(Rocq 9.2, `fib 26` evaluated by the kernel ≈ 2.4 s CPU):

| case | what | tactic time of the culprit | `Qed` jump | result |
|---|---|---|---|---|
| `no_check_conv` | `exact_no_check (eq_refl …)` | 0.01 s | 0 → 2.85 s | step 4 found |
| `opaque_bypass` | `Opaque` blocks tactics, not the kernel | 0.00 s | 0 → 2.30 s, then +2.64 s | both steps found |
| `nested_structure` | culprit in `{ - + }` nesting, slow `idtac` loop elsewhere | 0.00 s | 0 → 2.45 s | step 9 found |
| `two_jumps` | two kernel-slow steps | 0.00 s | 0 → 2.31 s | step 2 found (second step not reported: its cost is cached by the kernel) |
| `slow_tactic_only` | control: 0.79 s tactic, trivial `Qed` | 0.79 s | none | "the Qed is not slow" |

No real-world case is included yet.

## License

MIT (provisional).
