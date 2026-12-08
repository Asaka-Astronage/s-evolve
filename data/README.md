# Math Research Knowledge Bank (Open Subset)

This directory contains the **mathematics-only** subset of the structured knowledge bank distilled from active research on **Integer PFR**, **$\zeta(7)$ / $\zeta(5)$ irrationality**, **Frankl's union-closed sets conjecture**, and the **Erdős–Turán additive basis conjecture** (Dec 2026). All non-mathematics / finance entries have been strictly excluded.

## Files
- `math_verified_lemmas.jsonl` (**59 entries**): Distilled verified lemmas, reductions, and exact numerical checks (Lean 4, Python, and paper-verified claims).
- `math_counterexamples.jsonl` (**114 entries**): Distilled graveyard entries, falsified conjectures, errata, and dead-end strategies—useful for preventing AI research loops from repeating known failed directions.

## Usage & Caveats
- Each line is a UTF-8 JSON object (`problem`, `claim` / `false_claim`, `proof_summary` / `detail`, `tags`, `fp`, `time`).
- **Important**: As documented in the root README, do **not** treat static bank entries as authoritative overrides over fresh primary computations or Lean/CPU verification—always verify applicability conditions against the current problem state.

## Cap set benchmark

The [112-point certificate and replay instructions](capset_benchmark.md) give exact coordinates in six dimensions, the verification status, and results by seed.
