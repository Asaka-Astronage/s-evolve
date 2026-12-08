# S-EVOLVE

English | [日本語 (Japanese)](./README.ja.md)

**S-EVOLVE** is a lightweight, zero-dependency Python harness that pairs local LLMs on Apple Silicon (e.g., Mac Studio M5 Max 128 GB running DeepSeek-V4.1-Flash) with **deterministic CPU/Lean 4 verification, Markdown numerical table auditing, and template-locked FunSearch-style code search** for mathematical and quantitative research.

Instead of trusting raw local LLM outputs—or letting unverified compressed memories pollute future reasoning—S-EVOLVE puts strict deterministic gates between generation and acceptance.

## Core Design

1. **Deterministic Verification (`s_evolve/verifier.py`)**: Isolated Python subprocess helper (`python -I`) and Lean 4 + Mathlib checking with hard rejection of `sorry`, `admit`, `axiom`, and `native_decide`. *(Security note: `python -I` isolates Python startup/sys.path only and does not OS-sandbox filesystem/network permissions; for untrusted code, run inside an OS sandbox and score structured outputs in the parent process, as in `bench_capset.py`.)*
2. **Zero-LLM Lean 4 Prepass (`s_evolve/lean_prepass.py`)**: Runs `exact?` → `grind` on CPU before calling any LLM, extracts concrete proof terms from both inline and Lean 4.37+ multi-line `Try this:` outputs, preserves inner `have ... := by` blocks, and re-verifies the locked theorem statement.
3. **Markdown Numerical Table Auditor (`s_evolve/table_audit.py`)**: Full-cell numeric parser (floats, scientific notation like `1e-3`, fractions like `31/240`, escaped `\|` cells). Flags zero denominators, missing/ambiguous cells, and out-of-range ratios with line numbers (`ok=False` on any discrepancy or unverified row).
4. **Template-Locked FunSearch (`s_evolve/bench_capset.py`, `s_evolve/pfr_funsearch.py`)**: Locks group/domain arithmetic on the CPU side and asks the local LLM to generate only a short priority/generator function, scored deterministically in the parent process against identical-budget CPU baselines.
5. **Guarded Domain-Scoped Memory & Verifiable Artifact Index (`s_evolve/bank.py`)**: JSONL lemma/counterexample store with domain filtering, explicit `condition` fields, and Option-C external artifact indexing (`version`, `supersedes`, `evidence_type`, `artifact_hash`, `replay_cmd`; 7/7 independent replay PASS). Auto-commits are disabled by default to prevent stale-memory false rejections.
6. **Persistent Lean 4.37 REPL + 8B QLoRA & Full-Context Escalation (`s_evolve/lean_escalation.py`)**: Combines a fast 4-bit MLX 8B tactic engine on a persistent Lean 4.37 REPL (Mathlib imported once) with full non-leaking local-definition context, REPL error-driven repair, and recursive `sorry`-slot locking.

## Measured Field Results (Mac Studio M5 Max 128 GB, Dec 2026)

Local server: `DeepSeek-V4.1-Flash-1017` (2.81 bpw EXL3 via `mlx-serve v26.12.1`, `--kv-quant 8` verified identical 8-char output hash `027530e4` at 64K context / fixed prompt / temp 0 / 1,500 generated tokens, MTP depth 3, custom JP/Math/Finance resident expert seed reducing holdout SSD misses by `-4.05%`). Pure decode runs at **43–52 tok/s**; short real-world loops including prefill run at **37–44 tok/s**.

| Module / Experiment | Baseline | S-EVOLVE | Key Finding (Exact Scope) |
|---|---|---|---|
| **Cap Set $\mathbb{F}_3^6$, 180s search budget (3 seeds)** | CPU Local Search Only (~23,350 evals/seed): median **`82`** / max **`82`** *(5D$\times\{0,1\}$ product = `90`, max = `112`)* | Async CPU + Batch FunSearch (5 funcs/call): **median `96` (+14) / max `112` (exact theoretical optimum!)** | Per-seed scores were 96 (pure greedy), 84 (background CPU) and 112 (after polishing). [Coordinates, independent check and per-seed results](data/capset_benchmark.md) |
| **Lean 4 12-Problem Suite** (`lean4:v4.37.0-rc1`) | 4 / 12 (1-shot) | **9 / 12** (+5) | 7 solved by `exact?` prepass (**0 LLM calls**, 2.7–5.9 s each) + 2 already solved 1-shot; retry loop added 0 |
| **Markdown Table Audit** (`table_audit.py`) | Manual review | **3 discrepancy alerts** across 5 checks on 8 unseen research tasks | Separate column-consistency script verified 253 rows in PFR Round 6 (0 discrepancies) |
| **$\zeta(7)$ Configuration FunSearch** (real research) | `+30.85` (human P2, $z=6$) / `+28.37` (random, 600 evals) | **`+11.47`** (Gen 3; cumulative 600+0+600 model evals, 69–81 s/gen) | Found $z=0$ within prompted range `z=0..12` (random top `z=4` also shown); log-det sum verified to 10 digits by independent 80-digit code; 0 beat Fauzan |
| **Integer PFR $\mathbb{Z}/59\mathbb{Z}$ FunSearch** | `0.6262` (baseline $\eta_{\mathrm{thr}}$) | **`0.2719`** (Gen 1, 45.4 s) | Separate Round 6 run started from `0.27240` and reached `0.25757` (near prior Gaussian family value) with CPU polishing |
| **Optional Dynamic Memory PoC** (`MemT-1.0-Nano` 4-bit MLX) | `memory=off`: 0 / 3 (daily), 0 / 12 (research) | Daily: **3 / 3**, 20-turn **11 / 12**; Research stress: **2 / 12 strict** (6 / 12 manual semantic) | 21.2 GB peak RAM, 4.5 s write; **cross-turn numeric blending observed** (`0.25757` + `4.05%` → `4.0575`, `24.5` → `24.57`) |

## Honest Limitations & Lessons Learned

- **No open conjectures solved**: Neither $\zeta(7)$ (0 beat Fauzan; $z=0$ loses 2-adic gain) nor PFR proved new open theorems. Value lies in zero-API-cost search, automated verification, and fast falsification.
- **Compressed memory alone hallucinates math constants**: Both our `MemT-1.0-Nano` research stress test (`0.25757` + `4.05%` → `4.0575`) and external PHOTON ablations (`Altena-Works/Lux` v0.5: Compressed-Only `0.0%` vs Dynamic Raw Restoration `88.8%`) show that exact research facts must be verified against verbatim primary sources (`ID / condition / version / source hash`), not compressed states alone.
- **Evaluator isolation matters**: Locking group arithmetic on CPU gave 15/15 error-free runs on Cap Set $\mathbb{F}_3^6$, whereas asking DeepSeek to write high-dimensional group indexing from scratch ($F_3^n, F_5^n$ in PFR Round 6) caused timeouts and indexing bugs.

## Quick Start

Core modules require **Python 3.10+ standard library only** (`dependencies = []`):

```bash
git clone https://github.com/Asaka-Astronage/s-evolve.git
cd s-evolve

# 1. Run zero-dependency CPU unit tests (7/7)
python3 -m unittest discover -s tests -v

# 2. Independently verify the 96-point 4-line pure-greedy Cap Set in F_3^6 (0 LLM calls, 142,880 triples checked)
python3 s_evolve/verify_capset_96.py

# Reconstruct the known 112-point optimum and check all 227,920 triples.
python3 s_evolve/verify_capset_112.py --replay

# 3. Run Cap Set F_3^6 CPU baseline (or omit --baseline-only with a local OpenAI-compatible server)
python3 s_evolve/bench_capset.py --n 6 --baseline-only
```

## Open Math Research Dataset (`data/`)

The repository includes the **mathematics-only** distilled knowledge bank used in our experiments (strictly excluding all finance/trading data):
- `data/math_verified_lemmas.jsonl` (**59 entries**): verified lemmas, reductions, and numerical checks across Integer PFR, $\zeta(7)$, Frankl, and Erdős–Turán.
- `data/math_counterexamples.jsonl` (**114 entries**): falsified conjectures, errata, and graveyard dead-ends.

## License

The `s_evolve` core code in this repository is released under the **MIT License** (`LICENSE`).
Optional external backend scripts in `scripts/` (e.g., `setup_memt_poc.example.sh` referencing `tak633b/memt-mlx`) follow their respective upstream licenses (such as PolyForm Noncommercial) and are not bundled with the MIT core.
