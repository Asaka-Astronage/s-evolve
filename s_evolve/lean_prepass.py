#!/usr/bin/env python3
"""CPU-only Lean 4 prepass (`exact?` -> `grind`) with theorem-header preservation.

Solves routine Mathlib lemmas with zero LLM calls, extracts the concrete proof term
from Lean 4's `Try this:` output (both same-line and Lean 4.37+ next-line formats),
and re-verifies the original theorem statement with the concrete proof term.
"""
import re
import textwrap
import time

try:
    from .verifier import verify_lean
except ImportError:
    from verifier import verify_lean


def build_lean_code(header: str, stmt: str, tactic_body: str) -> str:
    """Assemble Lean 4 file while locking header/statement against LLM tampering."""
    body = (tactic_body or "").strip("\r\n")
    m_decl = re.match(r"^(?:import\b[^\n]*\n|open\b[^\n]*\n|\s)*(?:theorem|lemma|example)\b[\s\S]*?:=\s*by\b", body)
    if m_decl:
        body = body[m_decl.end():].strip("\r\n")
    body = textwrap.dedent(body).strip("\r\n")
    indented = "\n".join("  " + ln for ln in body.splitlines() if ln.strip())
    return f"{header}\n{stmt}\n{indented}\n"


def extract_try_this(output: str):
    """Extract concrete tactic/proof term from `Try this:` (same-line or next-line)."""
    lines = (output or "").splitlines()
    for i, ln in enumerate(lines):
        if "Try this:" in ln:
            s = ln.split("Try this:", 1)[1].strip()
            if not s and i + 1 < len(lines):
                s = lines[i + 1].strip()
            s = re.sub(r"^\[apply\]\s*", "", s).strip()
            if s:
                return s
    return None


def try_lean_cpu_prepass(header: str, stmt: str, lab_dir=None, timeout_s: int = 20) -> dict:
    """Run `exact?` then `grind` with 0 LLM calls; re-verify concrete proof term."""
    t0 = time.time()
    r_ex = verify_lean(build_lean_code(header, stmt, "exact?"), lab_dir=lab_dir, timeout_s=timeout_s)
    suggestion = extract_try_this((r_ex.get("stdout") or "") + "\n" + (r_ex.get("stderr") or ""))
    if r_ex["ok"] and suggestion:
        recheck = verify_lean(build_lean_code(header, stmt, suggestion), lab_dir=lab_dir, timeout_s=timeout_s)
        if recheck["ok"]:
            return {"ok": True, "method": "exact?", "proof": suggestion, "wall_s": round(time.time() - t0, 2)}
    r_gr = verify_lean(build_lean_code(header, stmt, "grind"), lab_dir=lab_dir, timeout_s=timeout_s)
    if r_gr["ok"]:
        return {"ok": True, "method": "grind", "proof": "grind", "wall_s": round(time.time() - t0, 2)}
    return {"ok": False, "method": None, "proof": None, "wall_s": round(time.time() - t0, 2)}
