(* Control: slow tactic, trivial Qed. The tool must say the Qed is not slow. *)
(* QB-EXPECT: none *)
Lemma slow_tac : True /\ True.
Proof.
  split.
  - do 600000 idtac. exact I.
  - exact I.
Qed.
