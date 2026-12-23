<div align="center">

# qed-bisect

**Français** · [English](README.md)

**Trouver l'étape de preuve qui rend un `Qed` Rocq lent.**<br/>
Et la distinguer des tactiques simplement lentes.

[![CI](https://github.com/aizelin/qed-bisect/actions/workflows/ci.yml/badge.svg)](https://github.com/aizelin/qed-bisect/actions/workflows/ci.yml)
[![Version](https://img.shields.io/github/v/release/aizelin/qed-bisect?color=283272)](https://github.com/aizelin/qed-bisect/releases)
[![Licence : Apache-2.0](https://img.shields.io/badge/licence-Apache--2.0-blue)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-283272)](pyproject.toml)
![Dépendances Python : aucune](https://img.shields.io/badge/d%C3%A9pendances%20Python-aucune-2e7d32)

[En bref](#en-bref) · [Installation](#installation) · [Démarrage rapide](#démarrage-rapide) · [Principe](#principe) · [Usage](#usage) · [Limites](#limites) · [Tests et cas mesurés](#tests-et-cas-mesurés) · [Contribuer](#contribuer)

</div>

---

## En bref

Un `Qed` lent, c'est le noyau de [Rocq](https://rocq-prover.org/) qui revérifie le terme de preuve. Le script de
tactiques a pu être rapide : un `simpl`, un `change` ou un `exact_no_check` peut laisser une conversion que seul le noyau
paie. Le wiki de Rocq ([Troubleshooting](https://github.com/rocq-prover/rocq/wiki/Troubleshooting)) décrit une recherche
à la main : couper la preuve, fermer le reste, chronométrer `Qed`. `qed-bisect` automatise cette recherche.

<p align="center">
  <img alt="qed-bisect découpe une preuve Rocq lente en pas, ferme le reste après le pas k par un axiome local, chronomètre le Qed et cherche sur k ; sur l'exemple fourni, le pas 2 ajoute 2,40 secondes et le pas 4 ajoute 1,87 seconde" src="docs/img/how-it-works.fr.svg" width="640">
</p>

- Localise les étapes où le temps du `Qed` bondit, avec une nouvelle mesure autour de chaque saut.
- Signale à part les tactiques lentes, grâce à un passage sans vérification du noyau.
- Chaque essai tourne dans son propre groupe de processus, avec un délai et une limite de mémoire facultative.
- Un seul fichier Python, bibliothèque standard seulement.

## Prérequis

- Linux, ou WSL sous Windows (groupes de processus ; `--max-rss-mb` lit `/proc`).
- Python 3.9 ou plus récent.
- Rocq (la commande `rocq` ; testé avec Rocq 9.2). Les dépendances du fichier doivent être déjà compilées.

## Installation

```sh
pipx install git+https://github.com/aizelin/qed-bisect@v0.1.0
# ou, dans un environnement virtuel :
python -m pip install git+https://github.com/aizelin/qed-bisect@v0.1.0
```

Cela installe la commande `qed-bisect`. L'outil s'utilise aussi sans installation : `python3 qed_bisect.py ...`.

## Démarrage rapide

Sur `cases/two_jumps.v`, où deux étapes utilisent `exact_no_check` pour laisser au noyau un calcul de Fibonacci :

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

Dans un projet, passez les options de Rocq après `--` :

```sh
qed-bisect src/Foo.v my_lemma --timeout 900 --max-rss-mb 16000 -- -Q src Foo
```

## Principe

1. Découper la preuve en étapes (puces et accolades restent collées à leur tactique).
2. Pour un préfixe de *k* étapes, fermer les buts restants avec un axiome local (`all: exact (qb_cheat _)`, plus les
   puces et accolades encore ouvertes) et compiler jusqu'au `Qed`. Son temps est lu dans la sortie de `-time-file`.
3. Chercher sur *k* les étapes où le temps du `Qed` bondit (l'excès restant est divisé par deux à chaque tour), et
   mesurer de nouveau les deux essais autour d'un saut (minimum de deux passages).
4. Un passage de plus, terminé par `Admitted` (sans vérification du noyau), donne le temps de chaque tactique.

Les temps sont du temps CPU utilisateur : l'horloge murale est trop bruitée sur une machine partagée. Seule la partie du
fichier qui précède le `Qed` visé est compilée, dans le dossier du fichier, sous forme de fichiers temporaires
`qbprobe_*` supprimés ensuite.

## Usage

```
qed-bisect FILE.v LEMMA [options] [-- rocq options]
```

| Option | Sens |
|---|---|
| `--rocq CMD` | commande du compilateur (par défaut `rocq c`) |
| `--timeout S` | secondes par essai (600 par défaut) ; au-delà, le groupe de processus de l'essai est tué |
| `--max-rss-mb N` | tue un essai qui dépasse cette mémoire résidente (Linux) |
| `--min-excess S` | ignore les sauts de `Qed` plus courts (0,3 s par défaut) |
| `--scan` | essaie chaque étape (linéaire) au lieu de chercher |
| `--no-confirm` | ne refait pas les deux mesures autour d'un saut |
| `--max-probes N` | nombre maximal d'essais de la recherche (60 par défaut) |
| `--profile JSON` | écrit aussi `-profile JSON` pour le passage des tactiques seules |
| `--json PATH` | écrit le rapport en JSON |
| `--full` | affiche toutes les étapes, pas seulement les notables |
| `-v`, `--verbose` | affiche chaque essai |
| `--version` | affiche la version et sort |

Code de retour : **0** rapport affiché, **2** entrée incorrecte (fichier absent, lemme inconnu, preuve qui ne compile
pas).

## Limites

- Preuves par tactiques `Lemma ... . Proof. ... Qed.` (ou `Defined`) ; ni `Next Obligation`, ni lemmes imbriqués.
- Les sélecteurs de but sur les accolades (`2: {`) ne sont pas compris.
- Une étape est accusée du saut qu'elle cause : un coût étalé sur beaucoup d'étapes est signalé comme tel.
- Les temps du noyau peuvent ne pas être monotones (partage de termes répétés entre étapes).

## Tests et cas mesurés

```sh
python -m unittest -v tests.test_qed_bisect
```

Les tests de l'analyseur et de la ligne de commande tournent partout ; ceux de bout en bout demandent `rocq` dans le
`PATH` (1 à 2 minutes environ) et sont sautés sans lui. Ils lancent les cinq cas de `cases/` (Rocq 9.2 ; `fib 26`
évalué par le noyau prend environ 2,4 s de CPU) :

| Cas | Contenu | Temps de la tactique en cause | Saut du `Qed` | Résultat |
|---|---|---|---|---|
| `no_check_conv` | `exact_no_check (eq_refl ...)` | 0,01 s | 0 → 2,85 s | étape trouvée |
| `opaque_bypass` | `Opaque` bloque les tactiques, pas le noyau | 0,00 s | 0 → 2,30 s, puis +2,64 s | les deux étapes trouvées |
| `nested_structure` | étape en cause imbriquée dans `{ - + }`, boucle `idtac` lente ailleurs | 0,00 s | 0 → 2,45 s | étape trouvée |
| `two_jumps` | deux étapes lentes pour le noyau, de coûts différents | 0,00 s | 0 → 2,40 s, puis +1,87 s | les deux étapes trouvées |
| `slow_tactic_only` | témoin : tactique de 0,79 s, `Qed` immédiat | 0,79 s | aucun | « the Qed is not slow » |

L'intégration continue lance toute la suite dans le conteneur `rocq/rocq-prover:9.2`.

## Travaux proches

`coq-tools` réduit les rapports de bogue, et la page « My proof is slow » du wiki d'UniMath décrit la même méthode
manuelle que le wiki de Rocq. Les auteurs ne connaissent pas d'autre outil qui automatise cette recherche.

## Voir aussi

[rocq-buildspeed](https://github.com/aizelin/rocq-buildspeed) montre où passe le temps d'un build entier, et
[rocq-ledger](https://github.com/aizelin/rocq-ledger) évite les recompilations inutiles.

## Contribuer

Rapports de bogue, cas de test et correctifs sont les bienvenus, en français ou en anglais : voir
[CONTRIBUTING.md](CONTRIBUTING.md) et le [code de conduite](CODE_OF_CONDUCT.md). Les problèmes de sécurité se signalent
en privé, comme indiqué dans [SECURITY.md](SECURITY.md).

## Citation

Pour citer cet outil dans un travail universitaire, utilisez les métadonnées de [CITATION.cff](CITATION.cff).

## Licence

Sous [licence Apache 2.0](LICENSE). Voir [NOTICE](NOTICE).
