# Real-Research Lean 4.37 Benchmark Evolution (15 Replayable Theorems)

All 15 theorems are extracted from real research Lean 4.37 files (`LemmaE.lean`, `CoverageFilter.lean`, `CoverageInterval.lean`, `FixedPair.lean`) and pass an independent original-proof replay gate before evaluation. Every candidate proof is independently verified from scratch with `sorry` / `admit` / `axiom` / `native_decide` strictly forbidden.

## Version Progression

| Version | Configuration | Solved | Newly Solved (Original Proof Lines) |
| :--- | :--- | :---: | :--- |
| **v0** | CPU tactics only (`FAST_CPU_TACTICS`) | **1 / 15** | `CoverageFilter__paper_density` (5) |
| **v1-8B** | 8B QLoRA + Persistent Lean 4.37 REPL BFS | **2 / 15** | `CoverageInterval__bezout` (12) |
| **v1-repair** | DeepSeek 1-stage + REPL error repair | **6 / 15** | `LemmaE__mem_U_iff` (10), `not_mem_U` (5), `U_mem` (5), `CoverageFilter__rejected_spec` (4) |
| **v2-bridge** | Intermediate `sorry` outline fix + Mathlib bridge | **7 / 15** | `FixedPair__remainder_spread` (14) |
| **v3-fullctx** | Full non-leaking file context (all preceding defs & lemma signatures) | **9 / 15** | `LemmaE__few_above` (18), `CoverageFilter__floor_survivor` (18) |
| **v4-recursive** | Recursive subgoal locking + expanded reasoning/output budget (`6500 / 2500`) | **11 / 15** | `CoverageInterval__consecutive_solutions` (22), `FixedPair__code_injective` (36) |

## Key Findings

- **91.7% (11 / 12) solved for theorems ≤ 36 lines** locally with zero API cost (`CoverageInterval` 2/2, `FixedPair` 2/2, `LemmaE` 4/6, `CoverageFilter` 3/5).
- **Remaining 4 unsolved**: 3 large theorems (`LemmaE__lemmaE` 232 lines, `LemmaE__stairs` 57 lines, `CoverageFilter__survivor` 48 lines) and 1 compact theorem (`CoverageFilter__quarter_injective` 16 lines).
- **Optimal 3-stage routing**:
  1. **Stage 1 (≤15s, free)**: CPU tactics + 8B QLoRA persistent REPL BFS (strong on standard Mathlib vocabulary: **17 / 24** unseen theorems, **11 / 12** dev suite).
  2. **Stage 2 (≤3 min, free)**: DeepSeek with full non-leaking local definitions & preceding lemma signatures + REPL error-driven repair (handles custom-definition theorems up to ~36 lines).
  3. **Stage 3 (escalation)**: Decompose >40-line master theorems into modular sub-lemmas with a frontier model or human mathematician, then feed the sub-lemmas back into Stages 1–2.

## Field-Tested Capability Boundary (Local 2.81bpw DeepSeek + 8B QLoRA)

| Category | Tasks | Field Evidence |
| :--- | :--- | :--- |
| **Strong (Zero-API Workhorse)** | Discrete/combinatorial FunSearch, ≤36-line Lean 4 lemmas, short symbolic checks, table auditing | Cap Set $\mathbb{F}_3^6$ `96` median / `112` optimum; Real-research Lean `11/12` (≤36 lines); `table_audit.py` 116-row PASS |
| **Marginal** | Smooth unimodal continuous parameter optimization | Matched by identical-budget CPU local search (0 extra gain in field PFR / $\zeta(7)$ runs) |
| **Escalate to Frontier / Human** | Long standalone complex implementations (>150 min), >40-line master Lean theorems, new conceptual frameworks | Standalone evaluator re-implementation failed after 150 min; >40-line theorems (`48–232` lines) require decomposition |

