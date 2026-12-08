"""S-EVOLVE: Local LLM + Deterministic CPU/Lean Verification Harness."""

from .verifier import extract_code_block, verify_lean, verify_python
from .table_audit import parse_markdown_tables, audit_ratio_table
from .lean_prepass import build_lean_code, extract_try_this, try_lean_cpu_prepass

__all__ = [
    "extract_code_block",
    "verify_python",
    "verify_lean",
    "parse_markdown_tables",
    "audit_ratio_table",
    "build_lean_code",
    "extract_try_this",
    "try_lean_cpu_prepass",
]
