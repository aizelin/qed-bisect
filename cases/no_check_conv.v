(* Copyright 2026 The qed-bisect Authors *)
(* SPDX-License-Identifier: Apache-2.0 *)
(* Qed slow, tactics fast: exact_no_check skips the check, the kernel pays at Qed. *)
Fixpoint fib (n : nat) : nat :=
  match n with
  | 0 => 0
  | S m => match m with 0 => 1 | S p => fib m + fib p end
  end.

Lemma slow_kernel : True /\ (fib 26 = 121393) /\ (1 + 1 = 2) /\ True.
Proof.
  split.
  - exact I.
  - split.
    + (* QB-EXPECT: exact_no_check *)
      exact_no_check (eq_refl 121393).
    + split.
      * reflexivity.
      * exact I.
Qed.
