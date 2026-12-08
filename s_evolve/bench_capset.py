#!/usr/bin/env python3
"""Stage 2: Template-Locked FunSearch on the Public Cap Set Problem (F_3^n).

Lesson from PFR Round 6 & zeta(7):
  Lock all group arithmetic & greedy construction on the CPU side.
  The local LLM ONLY writes `priority(el: tuple[int, ...]) -> float`.
  Each candidate is executed in an isolated subprocess (`python -I`) with
  strict static AST checks, then evaluated deterministically on F_3^n.

Proved maxima: n=4: 20 | n=5: 45 | n=6: 112
Published constructions giving lower bounds: n=7: 236 | n=8: 512

Usage:
  # CPU baseline only (no LLM needed):
  python3 ~/llm/s-evolve/bench_capset.py --n 6 --baseline-only

  # Full FunSearch against local DeepSeek server:
  python3 ~/llm/s-evolve/bench_capset.py --n 6 --gens 5 --url http://127.0.0.1:11234/v1
"""
import argparse
import ast
import itertools
import json
import math
import random
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

try:
    from verifier import extract_code_block
except ImportError:
    from s_evolve.verifier import extract_code_block

KNOWN_MAX = {4: 20, 5: 45, 6: 112}
CONSTRUCTION_LOWER_BOUND = {7: 236, 8: 512}
FORBIDDEN_AST = (ast.Import, ast.ImportFrom)
FORBIDDEN_NAMES = {"open", "exec", "eval", "compile", "__import__", "os", "sys", "subprocess", "Path"}


def all_vectors(n: int):
    return list(itertools.product((0, 1, 2), repeat=n))


def greedy_capset(n: int, priorities: list[float]) -> int:
    """Fast deterministic greedy cap-set builder on F_3^n (exact bitmask/array blocking)."""
    vecs = all_vectors(n)
    m = len(vecs)
    # Precompute index lookup via base-3 encoding
    pow3 = [3 ** (n - 1 - i) for i in range(n)]
    order = sorted(range(m), key=lambda idx: (-priorities[idx], idx))
    blocked = bytearray(m)
    chosen = []
    for idx in order:
        if blocked[idx]:
            continue
        v = vecs[idx]
        # For every previously chosen u, the third collinear point is (-u - v) mod 3
        for u in chosen:
            third_idx = 0
            for k in range(n):
                third_idx += ((3 - (u[k] + v[k]) % 3) % 3) * pow3[k]
            blocked[third_idx] = 1
        blocked[idx] = 1
        chosen.append(v)
    return len(chosen)


def verify_capset_valid(chosen: list[tuple[int, ...]]) -> bool:
    """Independent sanity check: no three distinct points satisfy x + y + z = 0 mod 3."""
    s = set(chosen)
    if len(s) != len(chosen):
        return False
    n = len(chosen[0]) if chosen else 0
    for i in range(len(chosen)):
        u = chosen[i]
        for j in range(i + 1, len(chosen)):
            v = chosen[j]
            third = tuple((3 - (u[k] + v[k]) % 3) % 3 for k in range(n))
            if third in s and third != u and third != v:
                return False
    return True


def static_check_priority(code: str) -> str | None:
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return f"SyntaxError: {e}"
    has_fn = False
    for node in ast.walk(tree):
        if isinstance(node, FORBIDDEN_AST):
            return "Import not allowed (math is pre-imported)"
        if isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            return f"Forbidden identifier: {node.id}"
        if isinstance(node, ast.FunctionDef) and node.name == "priority":
            has_fn = True
    if not has_fn:
        return "Missing `def priority(el)`"
    return None


def eval_priority_code_isolated(code: str, n: int, timeout_s: int = 8) -> dict:
    """Evaluate LLM-generated `priority(el)` in an isolated `python -I` subprocess."""
    err = static_check_priority(code)
    if err:
        return {"ok": False, "size": 0, "err": err}
    harness = f"""
import itertools, json, math

{code}

vecs = list(itertools.product((0, 1, 2), repeat={n}))
prios = []
for v in vecs:
    p = float(priority(v))
    if not math.isfinite(p):
        raise ValueError("non-finite priority")
    prios.append(p)
print(json.dumps(prios))
"""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
        tf.write(harness)
        tmp = tf.name
    try:
        p = subprocess.run([sys.executable, "-I", tmp], capture_output=True, text=True, timeout=timeout_s)
        if p.returncode != 0:
            return {"ok": False, "size": 0, "err": (p.stderr or p.stdout).strip()[:300]}
        prios = json.loads(p.stdout.strip())
        if len(prios) != 3 ** n:
            return {"ok": False, "size": 0, "err": "wrong length"}
        size = greedy_capset(n, prios)
        return {"ok": True, "size": size, "err": ""}
    except subprocess.TimeoutExpired:
        return {"ok": False, "size": 0, "err": f"TIMEOUT({timeout_s}s)"}
    except Exception as e:
        return {"ok": False, "size": 0, "err": str(e)[:200]}
    finally:
        Path(tmp).unlink(missing_ok=True)


def run_baselines(n: int, n_random: int = 100, seed: int = 42) -> dict:
    rng = random.Random(seed)
    m = 3 ** n
    t0 = time.time()
    rand_sizes = [greedy_capset(n, [rng.random() for _ in range(m)]) for _ in range(n_random)]
    # Simple baseline heuristics
    vecs = all_vectors(n)
    h_zeros = greedy_capset(n, [v.count(0) for v in vecs])
    h_nonzeros = greedy_capset(n, [n - v.count(0) for v in vecs])
    h_ones = greedy_capset(n, [v.count(1) for v in vecs])
    return {
        "n": n,
        "known_max": KNOWN_MAX.get(n),
        "construction_lower_bound": CONSTRUCTION_LOWER_BOUND.get(n),
        "random_trials": n_random,
        "random_mean": round(sum(rand_sizes) / len(rand_sizes), 2),
        "random_best": max(rand_sizes),
        "heuristic_count_zeros": h_zeros,
        "heuristic_count_nonzeros": h_nonzeros,
        "heuristic_count_ones": h_ones,
        "baseline_wall_s": round(time.time() - t0, 2),
    }


def call_llm(url: str, prompt: str, budget: int = 1200, max_tokens: int = 2400, temp: float = 0.6) -> tuple[str, float]:
    # Discover model id
    with urllib.request.urlopen(url + "/models", timeout=15) as r:
        mid = json.load(r)["data"][0]["id"]
    body = {
        "model": mid,
        "messages": [
            {"role": "system", "content": "You are a combinatorial mathematician writing concise, fast Python priority functions for FunSearch on the Cap Set problem in F_3^n."},
            {"role": "user", "content": prompt},
        ],
        "max_tokens": max_tokens,
        "temperature": temp,
        "reasoning_budget_tokens": budget,
    }
    t0 = time.time()
    req = urllib.request.Request(url + "/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        d = json.load(r)
    return (d["choices"][0]["message"].get("content") or "").strip(), round(time.time() - t0, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--gens", type=int, default=5)
    ap.add_argument("--per-gen", type=int, default=3, help="LLM variants per generation")
    ap.add_argument("--random-trials", type=int, default=100)
    ap.add_argument("--url", default="http://127.0.0.1:11234/v1")
    ap.add_argument("--baseline-only", action="store_true")
    args = ap.parse_args()

    base = run_baselines(args.n, n_random=args.random_trials)
    if base["known_max"] is not None:
        reference = f"known maximum = {base['known_max']}"
    elif base["construction_lower_bound"] is not None:
        reference = f"construction lower bound = {base['construction_lower_bound']}"
    else:
        reference = "no reference size listed"
    print(f"=== Cap Set F_3^{args.n} Baseline ({reference}) ===", flush=True)
    print(json.dumps(base, indent=2), flush=True)
    if args.baseline_only:
        return

    # Seed archive with simple baseline functions
    archive = [
        {
            "size": base["heuristic_count_nonzeros"],
            "gen": 0,
            "code": "def priority(el):\n    return float(len(el) - el.count(0))",
        },
        {
            "size": base["heuristic_count_zeros"],
            "gen": 0,
            "code": "def priority(el):\n    return float(el.count(0))",
        },
    ]

    history = []
    for gen in range(1, args.gens + 1):
        archive.sort(key=lambda x: -x["size"])
        top2 = archive[:2]
        prompt = (
            f"We are solving the Cap Set problem in F_3^{args.n} ({reference}).\n"
            f"A greedy builder sorts all {3**args.n} vectors in F_3^{args.n} by descending `priority(el)` and adds each vector that forms no 3-term arithmetic progression (x+y+z=0 mod 3) with already chosen vectors.\n\n"
            f"Current best functions:\n"
            + "\n\n".join(f"# Score: {item['size']}\n```python\n{item['code']}\n```" for item in top2)
            + "\n\nWrite ONE improved `def priority(el):` function (pure Python, `math` is already imported, NO imports, <= 35 lines).\n"
            "Exploit coordinate symmetry, weight-class preferences (counts of 0, 1, 2), parity/block structure, or non-linear interactions across positions.\n"
            "Return ONLY a single ```python ... ``` code block."
        )
        gen_best = 0
        gen_runs = []
        for k in range(args.per_gen):
            ans, wall = call_llm(args.url, prompt, temp=0.5 + 0.15 * k)
            code = extract_code_block(ans, "python", allow_unclosed=True)
            if not code:
                res = {"ok": False, "size": 0, "err": "NO_CODE"}
            else:
                res = eval_priority_code_isolated(code, args.n)
            gen_runs.append({"k": k + 1, "wall_s": wall, "ok": res["ok"], "size": res["size"], "err": res["err"]})
            if res["ok"]:
                gen_best = max(gen_best, res["size"])
                if not any(a["code"].strip() == code.strip() for a in archive):
                    archive.append({"size": res["size"], "gen": gen, "code": code.strip()})
            print(f"[gen {gen} try {k+1}] wall={wall}s ok={res['ok']} size={res['size']} err={res['err'][:80]}", flush=True)
        history.append({"gen": gen, "gen_best": gen_best, "overall_best": max(a["size"] for a in archive), "runs": gen_runs})

    archive.sort(key=lambda x: -x["size"])
    best = archive[0]
    out = {
        "baseline": base,
        "funsearch_best_size": best["size"],
        "best_gen": best["gen"],
        "best_code": best["code"],
        "history": history,
    }
    ts = time.strftime("%Y%m%d-%H%M%S")
    out_path = Path(f"runs/capset_n{args.n}_{ts}.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n=== DONE Cap Set F_3^{args.n}: random_best={base['random_best']} -> funsearch_best={best['size']} ({reference}) ===")
    print(f"Saved: {out_path}")

if __name__ == "__main__":
    main()
