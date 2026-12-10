#!/usr/bin/env python3
# Copyright 2026 The qed-bisect Authors
# SPDX-License-Identifier: Apache-2.0
"""qed-bisect: find the proof step that makes a Rocq `Qed` slow.

For a prefix of k proof steps, the remaining goals are closed with a local axiom
(`qb_cheat : forall A : Type, A`) and the file is compiled up to the `Qed`. The time
of that `Qed` (kernel re-check) is read from `-time-file`. A search over k finds the
steps where the `Qed` time jumps; a separate tactics-only run (`Admitted`) gives the
time of each tactic, so slow tactics and slow kernel checks are told apart.

Standard library only. Linux/WSL (process groups, /proc).  See README.md.
"""
import argparse, json, os, re, shlex, signal, subprocess, sys, tempfile, time

__version__ = "0.1.0"

AXIOM = "Axiom qb_cheat : forall (A : Type), A.\n"
CHEAT = "all: exact (qb_cheat _)."
KEYWORDS = r"(?:Lemma|Theorem|Corollary|Proposition|Fact|Remark|Example|Definition|Instance|Let|Local\s+Lemma|Local\s+Theorem)"
ENDERS = re.compile(r"(Qed|Defined|Admitted|Save Theorem|Save)\b")


# ---------------------------------------------------------------- parsing

def _skip_ws_comments(s, i):
    n = len(s)
    while i < n:
        if s[i].isspace():
            i += 1
        elif s.startswith("(*", i):
            depth, i = 1, i + 2
            while i < n and depth:
                if s.startswith("(*", i):
                    depth += 1; i += 2
                elif s.startswith("*)", i):
                    depth -= 1; i += 2
                elif s[i] == '"':
                    i = _skip_string(s, i)
                else:
                    i += 1
        else:
            break
    return i


def _skip_string(s, i):
    i += 1
    n = len(s)
    while i < n:
        if s[i] == '"':
            if i + 1 < n and s[i + 1] == '"':
                i += 2
                continue
            return i + 1
        i += 1
    return n


def split_sentences(s):
    """Split Rocq source into sentences. Returns [(start, end, kind, text)] with kind in
    'tac' (ends with a period), 'bullet', 'open' ({), 'close' (})."""
    out, i, n = [], 0, len(s)
    while True:
        i = _skip_ws_comments(s, i)
        if i >= n:
            break
        c = s[i]
        nxt = s[i + 1] if i + 1 < n else " "
        if c == "}":
            out.append((i, i + 1, "close", "}")); i += 1; continue
        if c == "{" and nxt.isspace():
            out.append((i, i + 1, "open", "{")); i += 1; continue
        if c in "-+*":
            j = i
            while j < n and s[j] == c:
                j += 1
            if j >= n or s[j].isspace():
                out.append((i, j, "bullet", s[i:j])); i = j; continue
        j = i
        while j < n:
            if s.startswith("(*", j):
                j = _skip_ws_comments(s, j); continue
            if s[j] == '"':
                j = _skip_string(s, j); continue
            if s[j] == "." and (j + 1 >= n or s[j + 1].isspace()) and not (j > i and s[j - 1] == "."):
                j += 1
                break
            j += 1
        out.append((i, j, "tac", s[i:j])); i = j
    return out


class Proof:
    """The target proof: header, steps (structure tokens glued to tactic sentences), ender."""

    def __init__(self, src, name):
        self.src = src
        sents = split_sentences(src)
        pat = re.compile(r"^" + KEYWORDS + r"\s+" + re.escape(name) + r"(?![\w'])")
        idx = next((k for k, x in enumerate(sents) if x[2] == "tac" and pat.match(x[3])), None)
        if idx is None:
            raise SystemExit("qed-bisect: statement of '%s' not found" % name)
        stmt = sents[idx]
        if ":=" in re.sub(r"\(\*.*?\*\)", "", stmt[3], flags=re.S) and not re.search(r":=\s*\.$", stmt[3]):
            raise SystemExit("qed-bisect: '%s' is defined by a term, not a tactic proof" % name)
        self.stmt_start = stmt[0]
        k = idx + 1
        if k < len(sents) and re.match(r"Proof\b", sents[k][3]):
            k += 1
        self.body_start = sents[k][0] if k < len(sents) else len(src)
        header_end = sents[k - 1][1]
        self.header_end = header_end
        toks = []
        while k < len(sents) and not (sents[k][2] == "tac" and ENDERS.match(sents[k][3])):
            toks.append(sents[k]); k += 1
        if k >= len(sents):
            raise SystemExit("qed-bisect: no Qed/Defined found for '%s'" % name)
        self.ender = sents[k]
        # steps: openers/bullets glue to the next tactic; closers glue to the previous step
        self.steps = []          # dicts: start, end, text, toks (list of token indices)
        pending = []
        for t in toks:
            if t[2] in ("bullet", "open"):
                pending.append(t)
            elif t[2] == "close":
                if self.steps:
                    self.steps[-1]["toks"].append(t); self.steps[-1]["end"] = t[1]
                else:
                    pending.append(t)
            else:
                first = pending[0][0] if pending else t[0]
                self.steps.append({"start": first, "end": t[1], "toks": pending + [t]})
                pending = []
        if pending:   # trailing structure tokens with no tactic
            if self.steps:
                self.steps[-1]["toks"] += pending; self.steps[-1]["end"] = pending[-1][1]
        for k2, st in enumerate(self.steps):
            st["text"] = src[st["start"]:st["end"]]
            st["line"] = src.count("\n", 0, st["start"]) + 1
        self.all_toks = [t for st in self.steps for t in st["toks"]]

    @staticmethod
    def _walk(toks, stack):
        """Apply structural tokens to a focus stack; returns list of levels (index of entry)."""
        levels = []
        for t in toks:
            kind, txt = t[2], t[3]
            if kind == "open":
                stack.append("{"); levels.append(len(stack) - 1)
            elif kind == "close":
                if stack and stack[-1] != "{":     # bullets inside the braces end with them
                    while stack and stack[-1] != "{":
                        stack.pop()
                levels.append(len(stack) - 1)
                if stack:
                    stack.pop()
            elif kind == "bullet":
                base = max([i for i, e in enumerate(stack) if e == "{"], default=-1) + 1   # bullets are scoped by braces
                same = [i for i in range(base, len(stack)) if stack[i] == txt]
                if same:
                    del stack[same[0] + 1:]          # sibling bullet: drop the deeper levels
                    levels.append(same[0])
                else:
                    stack.append(txt); levels.append(len(stack) - 1)
            else:
                levels.append(None)
        return levels

    def closure(self, k):
        """Text closing everything after the first k steps (k in 0..n)."""
        prefix = [t for st in self.steps[:k] for t in st["toks"]]
        suffix = [t for st in self.steps[k:] for t in st["toks"]]
        stack = []
        self._walk(prefix, stack)
        d = len(stack)
        parts = [CHEAT]
        levels = self._walk(suffix, stack)
        maxlv = d - 1       # a kept token must not sit inside content already closed by a cheat
        for t, lv in zip(suffix, levels):
            if t[2] == "tac" or lv is None or lv > maxlv:
                continue
            parts.append(t[3])
            maxlv = lv
            if t[2] in ("open", "bullet"):
                parts.append(CHEAT)
        return " ".join(parts) if k < len(self.steps) else ""

    def probe_text(self, k, ender=None, cheat_prefix=True):
        src = self.src
        pre = src[:self.stmt_start] + src[self.stmt_start:self.body_start]
        body = " ".join(src[st["start"]:st["end"]] for st in self.steps[:k])
        text = AXIOM + pre + body + ("\n" if body else "")
        if k < len(self.steps):
            text += self.closure(k) + "\n"
        text += (ender or self.ender[3]) + "\n"
        qed_off = len(text) - len(ender or self.ender[3]) - 1
        return text, qed_off


# ---------------------------------------------------------------- running

# "Chars a - b [text] 0.001 secs (0.001u,0.s)": user CPU time is used: it is far less
# sensitive to other processes (and to page-fault noise in system time) than the wall clock.
TIME_RE = re.compile(r"^Chars (\d+) - (\d+) \[.*\] ([0-9.]+) secs(?: \(([0-9.]*)u,([0-9.]*)s\))?", re.S)


def parse_time_file(path):
    res = {}
    try:
        with open(path, encoding="latin-1") as f:
            for line in f:
                m = TIME_RE.match(line.rstrip("\n"))
                if m:
                    wall = float(m.group(3))
                    cpu = float(m.group(4) or 0) if m.group(4) is not None else wall
                    res[int(m.group(1))] = (int(m.group(2)), cpu)
    except OSError:
        pass
    return res


def rss_group_kb(pgid):
    page_kb = os.sysconf("SC_PAGE_SIZE") // 1024
    total = 0
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open("/proc/%s/stat" % d, "rb") as f:
                st = f.read()
            rest = st[st.rindex(b")") + 2:].split()
            if int(rest[2]) != pgid:
                continue
            with open("/proc/%s/statm" % d) as f:
                total += int(f.read().split()[1]) * page_kb
        except (OSError, ValueError, IndexError):
            continue
    return total


def run_guarded(cmd, cwd, timeout, max_rss_mb):
    """Run cmd in its own process group; SIGKILL the group on timeout or RSS excess.
    Returns (returncode or None, reason, output)."""
    with tempfile.TemporaryFile() as out:
        p = subprocess.Popen(cmd, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        t0, reason = time.time(), None
        while True:
            try:
                p.wait(timeout=0.25)
                break
            except subprocess.TimeoutExpired:
                pass
            if timeout and time.time() - t0 > timeout:
                reason = "timeout"
            elif max_rss_mb and rss_group_kb(p.pid) > max_rss_mb * 1024:
                reason = "memory"
            if reason:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                p.wait()
                break
        out.seek(0)
        text = out.read().decode("utf-8", "replace")
    return (None if reason else p.returncode), reason, text


class Runner:
    def __init__(self, a, proof):
        self.a, self.proof = a, proof
        self.dir = os.path.dirname(os.path.abspath(a.file))
        self.stem = "qbprobe_%d" % os.getpid()
        self.cache = {}
        self.nprobes = 0

    def compile(self, text, tag, extra=()):
        name = "%s_%s" % (self.stem, tag)
        path = os.path.join(self.dir, name + ".v")
        tf = os.path.join(self.dir, name + ".time")
        with open(path, "w", encoding="latin-1", newline="") as f:
            f.write(text)
        cmd = shlex.split(self.a.rocq) + list(self.a.args) + ["-time-file", tf] + list(extra) + [name + ".v"]
        self.nprobes += 1
        try:
            rc, reason, out = run_guarded(cmd, self.dir, self.a.timeout, self.a.max_rss_mb)
            times = parse_time_file(tf)
        finally:
            for ext in (".v", ".time", ".vo", ".vok", ".vos", ".glob", ".aux", ".lia.cache"):
                for fn in (name + ext, "." + name + ext):
                    try:
                        os.remove(os.path.join(self.dir, fn))
                    except OSError:
                        pass
        return rc, reason, out, times

    def remeasure(self, k):
        """Measure again and keep the minimum (the least noisy estimate)."""
        old = self.cache.pop(k, None)
        new = self.qed_time(k)
        if old and old[1] == "ok" and new[1] == "ok" and old[0] < new[0]:
            self.cache[k] = old
        return self.cache[k]

    def qed_time(self, k):
        """Time of the Qed with k steps kept. Returns (seconds, status); status ok|timeout|memory|error."""
        if k in self.cache:
            return self.cache[k]
        text, off = self.proof.probe_text(k)
        rc, reason, out, times = self.compile(text, "k%d" % k)
        if reason:
            r = (float(self.a.timeout) if reason == "timeout" else float("inf"), reason)
        elif rc == 0 and off in times:     # rocq also times a Qed that the kernel rejects
            r = (times[off][1], "ok")
        else:
            r = (float("nan"), "error")
            self.last_error = out
        if self.a.verbose:
            print("  probe k=%d: %s %s" % (k, "%.2fs" % r[0], r[1]), file=sys.stderr)
        self.cache[k] = r
        return r


# ---------------------------------------------------------------- driver

def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="qed-bisect", description="Find the proof step that makes a Rocq Qed slow.",
        epilog="Exit status: 0 report printed, 2 bad input (file, lemma, proof that does not compile).")
    ap.add_argument("file")
    ap.add_argument("lemma")
    ap.add_argument("--rocq", default="rocq c", help="compiler command (default: 'rocq c')")
    ap.add_argument("--timeout", type=float, default=600, help="seconds per probe (default 600)")
    ap.add_argument("--max-rss-mb", type=int, default=0, help="kill a probe above this resident memory")
    ap.add_argument("--min-excess", type=float, default=0.3, help="ignore Qed jumps below this many seconds")
    ap.add_argument("--no-confirm", action="store_true", help="do not re-measure the two probes around a jump")
    ap.add_argument("--max-probes", type=int, default=60)
    ap.add_argument("--scan", action="store_true", help="probe every step (linear), not a search")
    ap.add_argument("--profile", metavar="JSON", help="also write `-profile JSON` for the tactics-only run")
    ap.add_argument("--json", metavar="PATH", help="write the report as JSON")
    ap.add_argument("--full", action="store_true", help="print every step, not only the notable ones")
    ap.add_argument("--verbose", "-v", action="store_true")
    ap.add_argument("--version", action="version", version="%(prog)s " + __version__)
    ap.add_argument("args", nargs="*", help="after `--`: arguments for rocq (-Q/-R, ...)")
    a = ap.parse_args(argv)
    a.profile_args = lambda: (["-profile", os.path.abspath(a.profile)] if a.profile else [])
    if os.name != "posix":
        print("qed-bisect: needs Linux or another POSIX system (process groups); on Windows, use WSL", file=sys.stderr)
        return 2
    try:
        with open(a.file, encoding="latin-1", newline="") as f:
            src = f.read()
    except OSError as e:
        print("qed-bisect: %s" % e, file=sys.stderr)
        return 2
    try:
        proof = Proof(src, a.lemma)
    except SystemExit as e:
        print(e.code, file=sys.stderr)
        return 2
    n = len(proof.steps)
    if n == 0:
        print("qed-bisect: empty proof", file=sys.stderr)
        return 2
    R = Runner(a, proof)
    print("%s: lemma %s, %d steps" % (a.file, a.lemma, n), file=sys.stderr)

    # 1. tactics-only run (Admitted): per-step tactic times
    tact = tactic_run(R)
    # 2. Qed at k = n (real proof) and k = 0 (baseline)
    qn, sn = R.qed_time(n)
    q0, s0 = R.qed_time(0)
    if sn == "error":
        print("full proof does not compile:\n" + R.last_error[-1500:], file=sys.stderr)
        return 2
    jumps = []
    total_excess = qn - q0
    if (s0 == "error"):
        print("prefix 0 does not compile:\n" + R.last_error[-1500:], file=sys.stderr)
        return 2
    if a.scan:
        prev = q0
        for k in range(1, n + 1):
            q, s = R.qed_time(k)
            if q - prev >= a.min_excess:
                jumps.append((k, prev, q))
            prev = q if q == q else prev
    else:
        lo, qlo = 0, q0
        while qn - qlo >= a.min_excess and R.nprobes < a.max_probes and lo < n:
            theta = qlo + (qn - qlo) / 2
            l, h = lo, n          # Q(l) < theta <= Q(h) assumed
            while h - l > 1 and R.nprobes < a.max_probes:
                m = (l + h) // 2
                q, s = R.qed_time(m)
                if s == "error":
                    break
                if q >= theta:
                    h = m
                else:
                    l = m
            qprev, _ = R.qed_time(h - 1)
            qh, _ = R.qed_time(h)
            if not a.no_confirm and qh - qprev >= a.min_excess and qh < a.timeout:
                qprev, _ = R.remeasure(h - 1)     # keep the minimum of two runs: noise guard
                qh, _ = R.remeasure(h)
            if qh - qprev >= a.min_excess:
                jumps.append((h, qprev, qh))
            lo, qlo = h, qh
    report(a, proof, tact, R, q0, qn, sn, jumps)
    if a.json:
        write_json(a, proof, tact, R, q0, qn, jumps)
    return 0


def tactic_run(R):
    """Return list of tactic seconds per step (None if unavailable)."""
    proof, a = R.proof, R.a
    n = len(proof.steps)
    text, off = proof.probe_text(n, ender="Admitted.")
    rc, reason, out, times = R.compile(text, "tac", extra=a.profile_args())
    # locate each token's start in the probe text: body is " ".join of step texts
    head = AXIOM + proof.src[:proof.body_start]
    pos = len(head)
    res = []
    for st in proof.steps:
        t, found = 0.0, False
        # each step text appears verbatim; its sentences start at known offsets inside
        for tok in st["toks"]:
            rel = tok[0] - st["start"]
            o = pos + rel
            if o in times:
                t += times[o][1]; found = True
        res.append(t if found else None)
        pos += (st["end"] - st["start"]) + 1
    if rc not in (0,) and reason is None:
        print("tactics-only run failed:\n" + out[-1500:], file=sys.stderr)
    return res


def fmt(x):
    return "   n/a" if x is None or x != x else ("%6.2f" % x if x != float("inf") else "   inf")


def report(a, proof, tact, R, q0, qn, sn, jumps):
    n = len(proof.steps)
    ttot = sum(t for t in tact if t)
    print()
    print("Qed (full proof): %.2fs [%s]   Qed baseline (all goals cheated): %.2fs   tactics total: %.2fs" % (qn, sn, q0, ttot))
    jset = {k: (p, q) for k, p, q in jumps}
    slow_t = {i + 1 for i, t in enumerate(tact) if t and t >= max(0.3, 0.2 * ttot)}
    print()
    print(" step  line  tactic_s  qed_before  qed_after  note")
    for i, st in enumerate(proof.steps):
        k = i + 1
        qa = R.cache.get(k)
        qb = R.cache.get(k - 1)
        note = []
        if k in jset:
            note.append("<== KERNEL-SLOW STEP (Qed +%.2fs)" % (jset[k][1] - jset[k][0]))
        if k in slow_t:
            note.append("slow tactic")
        if not (a.full or note or qa):
            continue
        snippet = " ".join(st["text"].split())[:60]
        print(" %4d %5d  %s  %s  %s  %s  %s" % (k, st["line"], fmt(tact[i]),
              fmt(qb[0]) if qb else "     .", fmt(qa[0]) if qa else "     .", snippet, " ".join(note)))
    print()
    if not jumps:
        if qn - q0 < a.min_excess:
            print("Verdict: the Qed is not slow (excess %.2fs)." % (qn - q0))
        else:
            print("Verdict: the Qed is slow (+%.2fs) but no single step accounts for it (spread out)." % (qn - q0))
    else:
        for k, p, q in sorted(jumps, key=lambda j: j[1] - j[2]):
            st = proof.steps[k - 1]
            print("Verdict: step %d (line %d) adds %.2fs to the Qed [%.2fs -> %.2fs]: %s"
                  % (k, st["line"], q - p, p, q, " ".join(st["text"].split())[:100]))
    if slow_t:
        print("Slow tactics (not a Qed problem unless also listed above): steps " + ", ".join(map(str, sorted(slow_t))))
    print("probes: %d" % R.nprobes, file=sys.stderr)


def write_json(a, proof, tact, R, q0, qn, jumps):
    d = {"file": a.file, "lemma": a.lemma, "qed_full": qn, "qed_baseline": q0,
         "steps": [{"step": i + 1, "line": st["line"], "text": st["text"], "tactic_s": tact[i],
                    "qed_after": R.cache.get(i + 1, (None,))[0]} for i, st in enumerate(proof.steps)],
         "jumps": [{"step": k, "before": p, "after": q} for k, p, q in jumps]}
    with open(a.json, "w") as f:
        json.dump(d, f, indent=1)


if __name__ == "__main__":
    sys.exit(main())
