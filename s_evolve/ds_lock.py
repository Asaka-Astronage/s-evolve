#!/usr/bin/env python3
"""Re-entrant exclusive file lock wrapper for local LLM endpoints (prevents concurrent GPU/server contention).

Uses `fcntl.flock(LOCK_EX)` with a `DS_LOCK_HELD=1` environment guard so nested wrappers never self-deadlock.
Usage:
  python3 -m s_evolve.ds_lock [--lock /tmp/s_evolve_llm.lock] [--timeout 600] -- <command...>
"""
from __future__ import annotations

import fcntl
import os
import subprocess
import sys
import time
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    lock_path = Path(os.environ.get("S_EVOLVE_LOCK", "/tmp/s_evolve_llm.lock"))
    timeout = None

    while args:
        if args[0] == "--lock" and len(args) >= 2:
            lock_path = Path(args[1])
            args = args[2:]
        elif args[0] == "--timeout" and len(args) >= 2:
            timeout = float(args[1])
            args = args[2:]
        elif args[0] == "--":
            args = args[1:]
            break
        else:
            break

    if not args:
        print(__doc__, file=sys.stderr)
        return 2

    if os.environ.get("DS_LOCK_HELD") == "1":
        try:
            return subprocess.run(args, timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            return 124

    lock_path.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["DS_LOCK_HELD"] = "1"
    with open(lock_path, "a") as lf:
        t0 = time.time()
        fcntl.flock(lf, fcntl.LOCK_EX)
        waited = time.time() - t0
        t1 = time.time()
        try:
            rc = subprocess.run(args, timeout=timeout, env=env).returncode
        except subprocess.TimeoutExpired:
            rc = 124
        print(f"[ds_lock] waited={waited:.1f}s elapsed={time.time() - t1:.1f}s rc={rc}", file=sys.stderr)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
