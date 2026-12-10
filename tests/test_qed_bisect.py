# Copyright 2026 The qed-bisect Authors
# SPDX-License-Identifier: Apache-2.0
import glob, json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import qed_bisect as qb

HAVE_ROCQ = shutil.which("rocq") is not None


class Splitter(unittest.TestCase):
    def test_sentences(self):
        s = 'Lemma a : True. (* c. *) Proof. split. - exact I. { auto. } "x. y". Qed.'
        kinds = [(t[2], t[3]) for t in qb.split_sentences(s)]
        self.assertEqual(kinds[0], ("tac", "Lemma a : True."))
        self.assertIn(("bullet", "-"), kinds)
        self.assertIn(("open", "{"), kinds)
        self.assertIn(("close", "}"), kinds)
        self.assertEqual(kinds[-1], ("tac", "Qed."))

    def test_steps_and_closure(self):
        src = "Lemma l : A.\nProof.\n split.\n - a.\n   + b.\n   + c.\n - { d. e. }\nQed.\n"
        p = qb.Proof(src, "l")
        self.assertEqual([" ".join(x["text"].split()) for x in p.steps],
                         ["split.", "- a.", "+ b.", "+ c.", "- { d.", "e. }"])
        # after '+ b.' the second '+' and the second '-' must be closed too
        c = p.closure(3)
        self.assertEqual(c.count("all: exact (qb_cheat _)."), 3)
        self.assertEqual(p.closure(len(p.steps)), "")

    def test_defined_by_term_rejected(self):
        with self.assertRaises(SystemExit):
            qb.Proof("Definition d := 1.\nQed.\n", "d")


@unittest.skipUnless(HAVE_ROCQ, "rocq not on PATH")
class Cases(unittest.TestCase):
    def run_case(self, path):
        with open(path, encoding="latin-1") as fh:
            src = fh.read()
        lemma = re.search(r"^(?:Lemma|Theorem)\s+(\w+)", src, re.M).group(1)
        expect = re.search(r"QB-EXPECT:\s*(\S+)", src).group(1)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "r.json")
            work = os.path.join(d, os.path.basename(path))
            shutil.copy(path, work)
            r = subprocess.run([sys.executable, os.path.join(ROOT, "qed_bisect.py"), work, lemma,
                                "--json", out, "--timeout", "300"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr[-800:])
            with open(out) as fh:
                rep = json.load(fh)
        return expect, rep

    def test_cases(self):
        for path in sorted(glob.glob(os.path.join(ROOT, "cases", "*.v"))):
            with self.subTest(case=os.path.basename(path)):
                expect, rep = self.run_case(path)
                if expect == "none":
                    self.assertEqual(rep["jumps"], [])
                    continue
                self.assertTrue(rep["jumps"], "no jump found")
                best = max(rep["jumps"], key=lambda j: j["after"] - j["before"])
                step = rep["steps"][best["step"] - 1]
                self.assertIn(expect, step["text"])
                # the culprit's tactic time is negligible next to its kernel time
                self.assertLess(step["tactic_s"], 0.1 * (best["after"] - best["before"]))


if __name__ == "__main__":
    unittest.main()
