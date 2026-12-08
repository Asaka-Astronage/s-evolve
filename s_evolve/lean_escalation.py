#!/usr/bin/env python3
"""S-EVOLVE v0.2: Non-leaking full-context extractor & error-driven Lean 4 escalation helpers.

Designed around measured field results (2/15 -> 11/15 on real research Lean 4.37 theorems):
  - Extracts all preceding local `def`/`abbrev`/`structure` bodies and preceding
    `theorem`/`lemma` type signatures (strictly stripping proof bodies to prevent leakage).
  - Allows `sorry` in intermediate decomposition outlines while forbidding `admit`/`axiom`/`native_decide`;
    final verification always enforces `verifier.FORBIDDEN_LEAN` (strictly forbidding `sorry`).
  - Supports indentation-safe splicing of closed leaf proofs back into `sorry` slots.
"""
import re
from pathlib import Path

from .verifier import strip_lean_comments

TOP_DECL_RE = re.compile(
    r"^(?:private\s+|protected\s+)?(?:theorem|lemma|def|noncomputable\s+def|structure|abbrev|instance|section|end|namespace|/-!|/--)\b"
)
THM_HEAD_RE = re.compile(r"^(?:private\s+|protected\s+)?(?:theorem|lemma)\s+([A-Za-z0-9_']+)\b")
DEF_HEAD_RE = re.compile(r"^(?:private\s+|protected\s+|noncomputable\s+)?(?:def|abbrev|structure)\s+([A-Za-z0-9_']+)\b")
FORBIDDEN_OUTLINE = re.compile(r"\b(admit|axiom|native_decide)\b")


def strip_imports(text: str) -> str:
    return "\n".join(ln for ln in text.splitlines() if not ln.strip().startswith("import "))


def parse_file_declarations_full(path: Path, def_char_limit: int = 2000, sig_char_limit: int = 800) -> list[dict]:
    """Split a Lean 4 file into theorems with complete non-leaking preceding definitions & lemma signatures."""
    txt = path.read_text(encoding="utf-8", errors="ignore")
    lines = txt.splitlines()
    n = len(lines)
    defs, thms = [], []
    i = 0
    while i < n:
        ln = lines[i]
        m_def = DEF_HEAD_RE.match(ln)
        m_thm = THM_HEAD_RE.match(ln)
        if m_def:
            name = m_def.group(1)
            j = i + 1
            while j < n and not TOP_DECL_RE.match(lines[j]):
                j += 1
            defs.append({"name": name, "line": i, "text": "\n".join(lines[i:j]).strip()[:def_char_limit]})
            i = j
            continue
        if m_thm:
            name = m_thm.group(1)
            j = i + 1
            while j < n and not TOP_DECL_RE.match(lines[j]):
                j += 1
            block_lines = lines[i:j]
            by_rel = None
            for k, bl in enumerate(block_lines):
                if re.search(r":=\s*by\b", bl):
                    by_rel = k
                    break
            if by_rel is not None:
                decl_lines = block_lines[: by_rel + 1]
                m_by = re.search(r"^(.*?:=\s*by)\b(.*)$", decl_lines[-1])
                inline_rest = m_by.group(2).strip() if m_by else ""
                decl_lines[-1] = m_by.group(1) if m_by else decl_lines[-1]
                body_lines = ([("  " + inline_rest)] if inline_rest else []) + block_lines[by_rel + 1 :]
                thms.append({
                    "id": f"{path.stem}__{name}",
                    "name": name,
                    "source": str(path),
                    "line": i,
                    "prefix": strip_imports("\n".join(lines[:i])),
                    "decl": "\n".join(decl_lines),
                    "orig_body": "\n".join(body_lines),
                    "prior_defs": list(defs),
                    "prior_thms": [
                        {"name": t["name"], "decl": t["decl"].split(":= by")[0].strip()[:sig_char_limit]}
                        for t in thms
                    ],
                })
            i = j
            continue
        i += 1
    return thms


def build_full_nonleaking_context(task: dict, max_chars: int = 18000) -> str:
    """Assemble all preceding local definitions and preceding theorem/lemma signatures (no proof bodies)."""
    parts = []
    if task.get("prior_defs"):
        parts.append("-- Local definitions (full):")
        for d in task["prior_defs"]:
            parts.append(d["text"])
    if task.get("prior_thms"):
        parts.append("\n-- Preceding theorems/lemmas in this file (signatures only):")
        for pt in task["prior_thms"]:
            parts.append(pt["decl"])
    ctx = "\n".join(parts)
    return ctx[-max_chars:] if len(ctx) > max_chars else ctx


def extract_outline_blocks(txt: str) -> list[str]:
    """Extract ```lean``` tactic blocks for intermediate outlines (forbids admit/axiom/native_decide)."""
    blocks = [b.strip() for b in re.findall(r"```(?:lean4?|)?\s*\n(.*?)```", txt, flags=re.DOTALL) if b.strip()]
    return [b for b in blocks if not FORBIDDEN_OUTLINE.search(strip_lean_comments(b))]


def splice_nth_sorry(outline: str, n_idx: int, replacement_body: str) -> str:
    """Replace the `n_idx`-th (0-based) `sorry` in `outline` with `replacement_body`, preserving indentation."""
    matches = list(re.finditer(r"([ \t]*)sorry\b", outline))
    if n_idx >= len(matches):
        raise ValueError(f"sorry index {n_idx} out of range ({len(matches)})")
    m = matches[n_idx]
    indent = m.group(1)
    lines = [ln.rstrip() for ln in replacement_body.splitlines() if ln.strip()]
    if not lines:
        return outline
    min_ind = min(len(ln) - len(ln.lstrip(" \t")) for ln in lines)
    norm_lines = [ln[min_ind:] for ln in lines]
    if len(norm_lines) == 1:
        rep = indent + norm_lines[0]
    else:
        before = outline[: m.start()]
        last_nl = before.rfind("\n")
        line_prefix = before[last_nl + 1 :]
        if line_prefix.strip():
            base_indent = re.match(r"([ \t]*)", line_prefix).group(1) + "  "
            rep = "\n" + "\n".join(base_indent + ln for ln in norm_lines)
        else:
            rep = "\n".join(indent + ln for ln in norm_lines)
    return outline[: m.start()] + rep + outline[m.end() :]
