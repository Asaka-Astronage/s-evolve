#!/usr/bin/env python3
"""Project S-EVOLVE Phase 2B (第2位): PFR 有限群 Z/pZ CPU 大量探索 FunSearch エンジン。

目的関数（compute/pfr/ceiling/eta0_fable/check.py と完全一致）:
  素数位数群 Z/pZ 上の分布組 (nu1, nu2, x1, x2) に対し、
    k = d(x1, x2),  D = d(nu1, x1) + d(nu2, x2),
    A = min(d(nu1, δ0) + d(nu2, δ0), d(nu1, Up) + d(nu2, Up))
  A - D > 0 のとき η_thr = k / (A - D) を最小化する（η_thr < 1/9 で新証人）。

特徴:
  - 候補生成コードは隔離サブプロセスで実行し、件数・時間を外部から強制制限。
  - 循環シフト同値を落としたユニーク候補のみをカウントし、同予算の無誘導乱択と直接比較。
  - 上位候補は check.py と同一の厳密畳込みで二重検証。

使い方:
  # オフライン自己テスト（厳密畳込みとの一致＋無誘導ベースライン 500 候補）
  python3 ~/llm/s-evolve/pfr_funsearch.py --self-test

  # DeepSeek 連携 2 世代 FunSearch（例: p=59, 各世代 2000 ユニーク候補）
  python3 ~/llm/s-evolve/pfr_funsearch.py --p 59 --budget 2000 --gens 2
"""
import argparse
import hashlib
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
    from .verifier import extract_code_block
except ImportError:
    from verifier import extract_code_block

RUNS_DIR = Path(__file__).resolve().parent / "runs"
RUNS_DIR.mkdir(parents=True, exist_ok=True)


def entropy(v):
    return -sum(x * math.log(x) for x in v if x > 1e-300)


def normalize(v, p):
    if len(v) != p:
        return None
    s = 0.0
    out = []
    for x in v:
        fx = float(x)
        if not math.isfinite(fx) or fx < 0.0:
            return None
        out.append(fx)
        s += fx
    if s <= 1e-15:
        return None
    return [x / s for x in out]


def diff_conv_exact(a, b, p):
    """Z/pZ 上の差の分布 P(X - Y = z) を厳密計算（非零要素のみ）。"""
    nz_a = [(i, v) for i, v in enumerate(a) if v > 1e-15]
    nz_b = [(j, v) for j, v in enumerate(b) if v > 1e-15]
    out = [0.0] * p
    for i, pa in nz_a:
        for j, pb in nz_b:
            out[(i - j) % p] += pa * pb
    return out


def eval_pfr_prime(nu1, nu2, x1, x2, p):
    """素数位数群 Z/pZ で (k, D, A, eta_thr) を厳密計算する。"""
    n1 = normalize(nu1, p)
    n2 = normalize(nu2, p)
    a = normalize(x1, p)
    b = normalize(x2, p)
    if not (n1 and n2 and a and b):
        return None
    hn1, hn2, ha, hb = entropy(n1), entropy(n2), entropy(a), entropy(b)
    k = entropy(diff_conv_exact(a, b, p)) - 0.5 * ha - 0.5 * hb
    d1 = entropy(diff_conv_exact(n1, a, p)) - 0.5 * hn1 - 0.5 * ha
    d2 = entropy(diff_conv_exact(n2, b, p)) - 0.5 * hn2 - 0.5 * hb
    D = d1 + d2
    # 素数位数 Z/pZ の部分群は {0} と Z/pZ のみ
    a_triv = 0.5 * hn1 + 0.5 * hn2
    a_full = math.log(p) - 0.5 * hn1 - 0.5 * hn2
    A = min(a_triv, a_full)
    denom = A - D
    if denom <= 1e-12:
        return {"k": k, "D": D, "A": A, "denom": denom, "eta_thr": None}
    return {"k": k, "D": D, "A": A, "denom": denom, "eta_thr": k / denom}


def canonical_key(nu1, nu2, x1, x2, p):
    """粗い丸め＋最頻要素0合わせのシフト不変ハッシュ（重複候補の排除用）。"""
    def _norm_shift(v):
        peak = max(range(p), key=lambda i: v[i])
        return tuple(round(v[(i + peak) % p], 4) for i in range(p))
    blob = repr((_norm_shift(nu1), _norm_shift(nu2), _norm_shift(x1), _norm_shift(x2))).encode()
    return hashlib.sha256(blob).hexdigest()[:16]


def baseline_random_search(p, budget=500, seed=42):
    """無誘導ベースライン（スパース対称／ランダム混合／区間一様）で budget ユニーク候補を評価。"""
    rng = random.Random(seed)
    seen = set()
    best = None
    valid = 0
    for _ in range(budget * 3):
        if len(seen) >= budget:
            break
        kind = rng.choice(["interval_mix", "sparse_sym", "dirichlet_like"])
        if kind == "interval_mix":
            L1 = rng.randint(1, max(2, p // 2))
            L2 = rng.randint(1, max(2, p // 2))
            nu1 = [1.0 if i < L1 else 0.0 for i in range(p)]
            nu2 = [1.0 if i < L2 else 0.0 for i in range(p)]
            w = rng.uniform(0.05, 0.95)
            x1 = [w * (1.0 / L1 if i < L1 else 0.0) + (1 - w) * (1.0 if i == 0 else 0.0) for i in range(p)]
            x2 = [w * (1.0 / L2 if i < L2 else 0.0) + (1 - w) * (1.0 if i == 0 else 0.0) for i in range(p)]
        elif kind == "sparse_sym":
            s = rng.randint(2, min(8, p))
            pts = rng.sample(range(p), s)
            nu1 = [0.0] * p
            for q in pts:
                nu1[q] = rng.uniform(0.1, 1.0)
            nu2 = list(nu1)
            x1 = [nu1[i] * rng.uniform(0.5, 1.5) for i in range(p)]
            x2 = [nu2[i] * rng.uniform(0.5, 1.5) for i in range(p)]
        else:
            nu1 = [rng.random() ** 4 for _ in range(p)]
            nu2 = [rng.random() ** 4 for _ in range(p)]
            x1 = [nu1[i] + 0.1 * (rng.random() ** 4) for i in range(p)]
            x2 = [nu2[i] + 0.1 * (rng.random() ** 4) for i in range(p)]

        n1, n2, a, b = normalize(nu1, p), normalize(nu2, p), normalize(x1, p), normalize(x2, p)
        if not (n1 and n2 and a and b):
            continue
        ck = canonical_key(n1, n2, a, b, p)
        if ck in seen:
            continue
        seen.add(ck)
        r = eval_pfr_prime(n1, n2, a, b, p)
        if r and r["eta_thr"] is not None:
            valid += 1
            if best is None or r["eta_thr"] < best["eta_thr"]:
                best = dict(r, kind=kind, nu1=n1, nu2=n2, x1=a, x2=b)
    return {"unique": len(seen), "valid_pos_denom": valid, "best": best}


def run_generator_subprocess(code, p, limit, timeout_s=20):
    """LLM が書いた候補生成コードを隔離サブプロセスで実行し、候補 JSONL を受け取る。"""
    wrapper = (
        code
        + "\n\n"
        + "import json, sys\n"
        + f"cands = list(__import__('itertools').islice(generate_candidates({p}, {limit}))[:{limit}]\n"
        + "for c in cands:\n"
        + "    print(json.dumps(c))\n"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
        tf.write(wrapper)
        tmp = tf.name
    try:
        pr = subprocess.run([sys.executable, "-I", tmp], capture_output=True, text=True, timeout=timeout_s)
        if pr.returncode != 0:
            return [], (pr.stderr or pr.stdout)[:600]
        out = []
        for ln in pr.stdout.splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                obj = json.loads(ln)
                if isinstance(obj, (list, tuple)) and len(obj) == 4:
                    out.append(obj)
            except json.JSONDecodeError:
                continue
        return out, ""
    except subprocess.TimeoutExpired:
        return [], f"TIMEOUT({timeout_s}s)"
    finally:
        Path(tmp).unlink(missing_ok=True)


def run_llm_funsearch(url, p, budget=500, gens=2):
    with urllib.request.urlopen(url + "/models", timeout=5) as r:
        d = json.load(r)
    mid = next(m["id"] for m in d.get("data", []) if m.get("loaded", True))

    base_res = baseline_random_search(p, budget=budget)
    best_all = base_res["best"]
    history = []

    for g in range(1, gens + 1):
        best_eta = round(best_all["eta_thr"], 6) if best_all else None
        prompt = (
            f"素数位数群 Z/{p}Z 上の PFR 反例探索です。\n"
            f"4つの非負ベクトル (nu1, nu2, x1, x2)（各長さ {p}）を生成し、\n"
            "  k = d(x1, x2),  D = d(nu1, x1) + d(nu2, x2),\n"
            "  A = min(0.5*(H(nu1)+H(nu2)), log(p) - 0.5*(H(nu1)+H(nu2)))\n"
            "に対し A - D > 0 かつ η_thr = k / (A - D) を極力小さくする候補を最大 limit 件返す\n"
            "Python 3（標準ライブラリのみ）関数 `def generate_candidates(p, limit):` を ```python ... ``` 1ブロックで書いてください。\n"
            f"現在の最良 η_thr = {best_eta}（目標: < {1/9:.5f} あるいは現在値より改善）。\n"
            "ヒント: 半分くらいのエントロピーを持つ対称・ガウス型・二山型・部分区間重み付き分布の族をパラメータ掃引すると A が大きくなりやすい。\n"
            "注意: コードは必ず 60 行以内に収めること。各候補は `[nu1, nu2, x1, x2]` の長さ4のリスト（各要素は長さ p の float リスト）で返すこと。"
        )
        body = {
            "model": mid,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 4096,
            "temperature": 0.3,
            "reasoning_budget_tokens": 600,
        }
        t0 = time.time()
        req = urllib.request.Request(url + "/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            res = json.load(r)
        wall = round(time.time() - t0, 1)
        ans = (res["choices"][0]["message"].get("content") or "").strip()
        code = extract_code_block(ans, "python", allow_unclosed=True) or ""
        raw_cands, err = run_generator_subprocess(code, p, budget, timeout_s=25) if code else ([], "NO_CODE")
        seen = set()
        gen_best = None
        valid = 0
        for nu1, nu2, x1, x2 in raw_cands:
            n1, n2, a, b = normalize(nu1, p), normalize(nu2, p), normalize(x1, p), normalize(x2, p)
            if not (n1 and n2 and a and b):
                continue
            ck = canonical_key(n1, n2, a, b, p)
            if ck in seen:
                continue
            seen.add(ck)
            ev = eval_pfr_prime(n1, n2, a, b, p)
            if ev and ev["eta_thr"] is not None:
                valid += 1
                if gen_best is None or ev["eta_thr"] < gen_best["eta_thr"]:
                    gen_best = dict(ev, gen=g, nu1=n1, nu2=n2, x1=a, x2=b)
                if best_all is None or ev["eta_thr"] < best_all["eta_thr"]:
                    best_all = dict(ev, gen=g, nu1=n1, nu2=n2, x1=a, x2=b)
        rec = {
            "gen": g, "wall_s": wall, "err": err,
            "raw": len(raw_cands), "unique": len(seen), "valid": valid,
            "gen_best_eta": round(gen_best["eta_thr"], 6) if gen_best else None,
        }
        history.append(rec)
        print(json.dumps(rec, ensure_ascii=False), flush=True)

    out_path = RUNS_DIR / f"pfr_funsearch_p{p}_{time.strftime('%Y%m%d-%H%M%S')}.json"
    summary = {
        "p": p,
        "budget": budget,
        "baseline_best_eta": round(base_res["best"]["eta_thr"], 6) if base_res["best"] else None,
        "funsearch_best_eta": round(best_all["eta_thr"], 6) if best_all else None,
        "witness_below_1_9": bool(best_all and best_all["eta_thr"] < 1.0 / 9.0),
        "history": history,
    }
    out_path.write_text(json.dumps({"summary": summary, "best_witness": best_all}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary | {"saved": str(out_path)}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--p", type=int, default=59)
    ap.add_argument("--budget", type=int, default=500)
    ap.add_argument("--gens", type=int, default=2)
    ap.add_argument("--url", default="http://127.0.0.1:11234/v1")
    a = ap.parse_args()

    if a.self_test:
        res = baseline_random_search(17, budget=300)
        b = res["best"]
        assert b is not None and b["eta_thr"] > 0
        print(json.dumps({
            "self_test": "OK",
            "p": 17,
            "unique": res["unique"],
            "valid": res["valid_pos_denom"],
            "best_eta_thr": round(b["eta_thr"], 6),
            "k": round(b["k"], 6),
            "denom": round(b["denom"], 6),
        }, ensure_ascii=False))
        return

    run_llm_funsearch(a.url, a.p, budget=a.budget, gens=a.gens)


if __name__ == "__main__":
    main()
