(* Copyright 2026 The qed-bisect Authors *)
(* SPDX-License-Identifier: Apache-2.0 *)
(* Two kernel-slow steps of different cost: both are reported. *)
Fixpoint fib (n : nat) : nat :=
  match n with
  | 0 => 0
  | S m => match m with 0 => 1 | S p => fib m + fib p end
  end.

Lemma two : fib 26 = 121393 /\ fib 26 = 121393 /\ 2 + 2 = 4 /\ True.
Proof.
  split.
  { (* QB-EXPECT: exact_no_check *)
    exact_no_check (eq_refl 121393). }
  split.
  { exact_no_check (eq_refl 75025). }
  split.
  { reflexivity. }
  exact I.
Qed.
