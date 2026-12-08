#!/usr/bin/env python3
"""Zero-LLM, 1-command independent verifier for the 82-point Cap Set in F_3^6.

Reconstructs the 82-point set from the priority function discovered by DeepSeek-V4.1
in Gen 2 of bench_capset.py and exhaustively verifies all C(82, 3) = 88,560 triples
contain zero 3-term arithmetic progressions (x + y + z = 0 mod 3).
"""
import itertools
import sys


def priority(el):
    z = el.count(0)
    w = 6 - z
    o = el.count(1)
    t = el.count(2)
    score = -2.2 * abs(w - 3) + 1.6 * min(w, z) - 0.65 * abs(o - t)
    blocks = [(el[0], el[1]), (el[2], el[3]), (el[4], el[5])]
    bs = [(a + b) % 3 for a, b in blocks]
    score += 0.9 * bs.count(0) - 0.45 * bs.count(1) - 0.45 * bs.count(2)
    alt = 0
    for i in range(6):
        if el[i] == 1:
            alt += 1 if i % 2 == 0 else -1
        elif el[i] == 2:
            alt -= 1 if i % 2 == 0 else -1
    score += 0.35 * abs(alt)
    s = sum(el) % 3
    score += 0.25 if s == 0 else (0.08 if s == 1 else -0.12)
    run = maxrun = 1
    for i in range(1, 6):
        if el[i] == el[i - 1]:
            run += 1
            maxrun = max(maxrun, run)
        else:
            run = 1
    score -= 0.28 * maxrun
    for i in range(3):
        if el[i] != 0:
            score += 0.06
    for i in range(3, 6):
        if el[i] == 0:
            score += 0.05
    return score


def main():
    vecs = list(itertools.product((0, 1, 2), repeat=6))
    order = sorted(vecs, key=lambda v: (-priority(v), v))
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

    # Exhaustive independent verification over all C(N, 3) distinct triples
    triples_checked = 0
    violations = 0
    n = len(chosen)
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
    if n != 82 or violations != 0:
        sys.exit(1)
    print("VERIFIED: valid 82-point Cap Set in F_3^6.")


if __name__ == "__main__":
    main()
