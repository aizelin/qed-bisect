(* Copyright 2026 The qed-bisect Authors *)
(* SPDX-License-Identifier: Apache-2.0 *)
(* Opaque only restricts tactics: the kernel still unfolds. A step that bypasses the
   tactic-side check pushes the whole computation onto the Qed. *)
Fixpoint fib (n : nat) : nat :=
  match n with
  | 0 => 0
  | S m => match m with 0 => 1 | S p => fib m + fib p end
  end.
Definition big := fib 26.
Opaque big.

Lemma opaque_bypass : forall n : nat, n = n -> big = 121393.
Proof.
  intros n Hn.
  clear Hn.
  destruct n as [| m].
  - (* QB-EXPECT: exact_no_check *)
    exact_no_check (eq_refl 121393).
  - exact_no_check (eq_refl 121393).
Qed.
