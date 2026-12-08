#!/usr/bin/env python3
"""Zero-LLM, deterministic 1-command verifier for the 96-point pure-greedy Cap Set in F_3^6.

Reconstructs the 96-point set from the 4-line quadratic-form priority function discovered
by DeepSeek-V4.1 in Call 1 (49.8s) of bench_capset_ablation_v2.py (beating both CPU-only
local search ceiling 82 and the 5D x {0,1} product baseline 90), and exhaustively checks
all C(96, 3) = 142,880 distinct triples for zero 3-term arithmetic progressions.
"""
import itertools
import sys


def priority_1(el):
    x0, x1, x2, x3, x4, x5 = el
    q = (x0 * x0 + x1 * x1 + x2 * x2 + x3 * x3 + x4 * x4 + x5 * x5) % 3
    q2 = (x0 * x1 + x2 * x3 + x4 * x5) % 3
    w = len(el) - el.count(0)
    return float(100 * q + 10 * q2 + w)


def main():
    vecs = list(itertools.product((0, 1, 2), repeat=6))
    order = sorted(vecs, key=lambda v: (-priority_1(v), v))
    chosen = []
    chosen_set = set()
    for v in order:
        ok = True
        for u in chosen:
            third = tuple((3 - (u[k] + v[k]) % 3) % 3 for k in range(6))
            if third in chosen_set:
                ok = False
                break
        if ok:
            chosen.append(v)
            chosen_set.add(v)

    n = len(chosen)
    triples_checked = 0
    violations = 0
    for i in range(n):
        a = chosen[i]
        for j in range(i + 1, n):
            b = chosen[j]
            for k in range(j + 1, n):
                c = chosen[k]
                triples_checked += 1
                if all((a[d] + b[d] + c[d]) % 3 == 0 for d in range(6)):
                    violations += 1

    print(f"Cap Set F_3^6 reconstructed size: {n}")
    print(f"Exhaustive triples checked: {triples_checked}")
    print(f"3-term AP violations: {violations}")
    if n != 96 or violations != 0:
        sys.exit(1)
    print("VERIFIED: valid 96-point Cap Set in F_3^6 (4-line pure greedy, 0 polishing).")


if __name__ == "__main__":
    main()
