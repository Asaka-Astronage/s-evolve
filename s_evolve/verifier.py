#!/usr/bin/env python3
"""Project S-EVOLVE: 自動検証器（Python 反例チェッカー ＋ オプション Lean 4 検証）。"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def strip_lean_comments(code: str) -> str:
    """Remove Lean 4 line comments (`-- ...`) and nested block comments (`/- ... -/`)."""
    out = []
    i, n = 0, len(code)
    depth = 0
    while i < n:
        if depth == 0 and code[i : i + 2] == "--":
            while i < n and code[i] != "\n":
                i += 1
        elif code[i : i + 2] == "/-":
            depth += 1
            i += 2
        elif depth > 0 and code[i : i + 2] == "-/":
            depth -= 1
            i += 2
        else:
            if depth == 0:
                out.append(code[i])
            i += 1
    return "".join(out)


FORBIDDEN_LEAN = re.compile(r"\b(sorry|admit|axiom|native_decide)\b")


def extract_code_block(text, lang="python", allow_unclosed=False):
    if lang == "python":
        pat = r"```(?:python|py)\s*\n(.*?)```"
    else:
        pat = rf"```(?:{re.escape(lang)})\s*\n(.*?)```"
    blocks = re.findall(pat, text or "", flags=re.DOTALL | re.IGNORECASE)
    if blocks:
        return blocks[-1].strip()
    if allow_unclosed and text:
        m = re.search(rf"```(?:{re.escape(lang)}|py)?\s*\n(.*)$", text, flags=re.DOTALL | re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return None


def verify_python(code, timeout_s=15, require_pass=True):
    """Python スクリプトを隔離実行し、PASS / FAIL / DONE / ERROR を判定する。"""
    if not code or not code.strip():
        return {"ok": False, "status": "NO_CODE", "rc": None, "stdout": "", "stderr": "", "fail_lines": []}
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
        tf.write(code)
        tmp_path = tf.name
    try:
        p = subprocess.run(
            [sys.executable, "-I", tmp_path],
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
        stdout = (p.stdout or "")[:4000]
        stderr = (p.stderr or "")[:2000]
        fail_lines = [l.strip() for l in stdout.splitlines() if "FAIL" in l]
        if require_pass:
            ok = (p.returncode == 0) and ("PASS" in stdout) and not fail_lines
            status = "PASS" if ok else ("FAIL" if fail_lines else f"ERROR(rc={p.returncode})")
        else:
            ok = (p.returncode == 0) and bool(stdout.strip())
            status = ("FAIL" if fail_lines else "DONE") if ok else (f"EMPTY(rc={p.returncode})" if p.returncode == 0 else f"ERROR(rc={p.returncode})")
        return {
            "ok": ok,
            "status": status,
            "rc": p.returncode,
            "stdout": stdout,
            "stderr": stderr,
            "fail_lines": fail_lines,
        }
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "status": f"TIMEOUT({timeout_s}s)",
            "rc": -1,
            "stdout": "",
            "stderr": f"timeout ({timeout_s}s)",
            "fail_lines": [],
        }
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def verify_lean(code, lab_dir=None, timeout_s=120):
    """Verify Lean 4 code in a local Lake/Mathlib project (set S_EVOLVE_LEAN_DIR or pass lab_dir). Rejects sorry/admit/axiom/native_decide."""
    import os
    if lab_dir is None:
        lab_dir = os.environ.get("S_EVOLVE_LEAN_DIR", str(Path.cwd()))
    if not code or not code.strip():
        return {"ok": False, "status": "NO_CODE", "rc": None, "stdout": "", "stderr": ""}
    m = FORBIDDEN_LEAN.search(strip_lean_comments(code))
    if m:
        return {
            "ok": False,
            "status": f"FORBIDDEN({m.group(1)})",
            "rc": -2,
            "stdout": "",
            "stderr": f"forbidden token found: {m.group(1)}",
        }
    lab = Path(lab_dir)
    if not lab.exists():
        return {"ok": False, "status": "NO_LEAN_LAB", "rc": -3, "stdout": "", "stderr": f"missing {lab}"}
    with tempfile.NamedTemporaryFile("w", suffix=".lean", dir=str(lab), delete=False, encoding="utf-8") as tf:
        tf.write(code)
        tmp_path = tf.name
    try:
        import os
        env = dict(os.environ)
        elan_dir = Path(env.get("ELAN_HOME", str(Path.home() / ".elan")))
        env["PATH"] = f"/opt/homebrew/bin:{elan_dir / 'bin'}:" + env.get("PATH", "")
        if elan_dir.exists():
            env.setdefault("ELAN_HOME", str(elan_dir))
        p = subprocess.run(
            ["lake", "env", "lean", tmp_path],
            cwd=str(lab),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
        ok = p.returncode == 0
        return {
            "ok": ok,
            "status": "PASS" if ok else f"FAIL(rc={p.returncode})",
            "rc": p.returncode,
            "stdout": (p.stdout or "")[:4000],
            "stderr": (p.stderr or "")[:2000],
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "status": f"TIMEOUT({timeout_s}s)", "rc": -1, "stdout": "", "stderr": "timeout"}
    finally:
        Path(tmp_path).unlink(missing_ok=True)
