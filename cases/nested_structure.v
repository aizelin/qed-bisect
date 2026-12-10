(* Copyright 2026 The qed-bisect Authors *)
(* SPDX-License-Identifier: Apache-2.0 *)
(* Bullets and braces: the slow step sits deep inside nested focus; a slow tactic
   (idtac loop) elsewhere must not be reported as a kernel problem. *)
Fixpoint fib (n : nat) : nat :=
  match n with
  | 0 => 0
  | S m => match m with 0 => 1 | S p => fib m + fib p end
  end.

Lemma nested : (True /\ True) /\ ((fib 26 = 121393 /\ True) /\ (True /\ True)) /\ True.
Proof.
  split.
  - split.
    + do 150000 idtac. exact I.
    + exact I.
  - split.
    + { split.
        - split.
          + (* QB-EXPECT: exact_no_check *)
            exact_no_check (eq_refl 121393).
          + exact I.
        - split; exact I. }
    + exact I.
Qed.
