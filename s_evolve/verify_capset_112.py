"""Check the archived F_3^6 cap, or replay its construction with --replay."""
import argparse
import itertools
import random
from functools import lru_cache
from pathlib import Path


POINTS = Path(__file__).resolve().parents[1] / "data" / "capset_112.txt"


def read_cap(path):
    rows = path.read_text(encoding="ascii").splitlines()
    if any(len(row) != 6 or set(row) - set("012") for row in rows):
        raise ValueError("each row must contain exactly six ternary digits")
    if len(rows) != 112 or len(set(rows)) != 112:
        raise ValueError("expected 112 distinct points")
    return [tuple(map(int, row)) for row in rows]


def check_triples(points):
    checked = 0
    for a, b, c in itertools.combinations(points, 3):
        if all((x + y + z) % 3 == 0 for x, y, z in zip(a, b, c)):
            raise ValueError(f"collinear triple {a}, {b}, {c}")
        checked += 1
    return checked


def priority(point):
    """The fifth priority of the second batch, with cyclic coordinate indices."""
    zeros, ones, twos = (point.count(value) for value in range(3))
    quad = sum(x * (x + point[(i + 2) % 6]) for i, x in enumerate(point)) % 3
    bonus = (zeros, ones, twos) in {(0, 3, 3), (1, 2, 3), (1, 3, 2), (2, 2, 2)}
    return 45 * (quad == 0) + 18 * (quad == 1) + 7 * (6 - zeros) - abs(ones - twos) + 20 * bonus


@lru_cache(maxsize=None)
def third(a, b):
    return tuple((-x - y) % 3 for x, y in zip(a, b))


def refill(kept, order):
    cap = list(kept)
    blocked = set(cap)
    blocked.update(third(a, b) for a, b in itertools.combinations(cap, 2))
    for point in order:
        if point not in blocked:
            blocked.update(third(point, other) for other in cap)
            blocked.add(point)
            cap.append(point)
    return cap


def replay():
    points = list(itertools.product(range(3), repeat=6))
    current = refill([], sorted(points, key=lambda point: (-priority(point), point)))
    raw_size = len(current)
    rng = random.Random(303)
    for _ in range(80):
        shuffled = current.copy()
        rng.shuffle(shuffled)
        kept = shuffled[max(2, len(current) // 4):]
        rng.shuffle(points)
        candidate = refill(kept, points)
        if len(candidate) >= len(current):
            current = candidate
        if len(current) == 112:
            break
    return raw_size, current


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true", help="regenerate and compare all coordinates")
    args = parser.parse_args()
    points = read_cap(POINTS)
    print(f"Verified {len(points)} distinct points and {check_triples(points):,} triples.")
    if args.replay:
        size, rebuilt = replay()
        if size != 82 or set(rebuilt) != set(points):
            raise ValueError("the replay did not reproduce the archived cap")
        print(f"Replay matched all 112 points, from a greedy start of {size}.")


if __name__ == "__main__":
    main()
