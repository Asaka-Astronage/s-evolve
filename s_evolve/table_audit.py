#!/usr/bin/env python3
"""S-EVOLVE: Deterministic Markdown numerical table auditor (CPU-side).

Parses full numeric cells (floats, scientific notation like 1e-3, and fractions like 31/240),
flags missing/ambiguous cells and zero denominators as unverified rows with line numbers,
and returns ok=False whenever any discrepancy or ambiguity is found.
"""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path

_SCI_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_FRAC_RE = re.compile(r"^([+-]?\d+(?:\.\d+)?)\s*/\s*([+-]?\d+(?:\.\d+)?)$")


def parse_number(cell):
    """Parse an entire cleaned cell as a finite float (supports sci-notation and fractions)."""
    s = (cell or "").replace("**", "").replace("`", "").replace(",", "").replace("−", "-").strip()
    if not s:
        return None
    # Strip trailing percent sign only if the rest is a pure number
    if s.endswith("%"):
        s = s[:-1].strip()
    m_frac = _FRAC_RE.match(s)
    if m_frac:
        num, den = float(m_frac.group(1)), float(m_frac.group(2))
        if den == 0:
            return None
        val = num / den
        return val if math.isfinite(val) else None
    if _SCI_RE.match(s):
        try:
            val = float(s)
            return val if math.isfinite(val) else None
        except ValueError:
            return None
    return None


def _split_md_row(line):
    s = line.strip().strip("|").replace("\\|", "\x00")
    return [c.replace("\x00", "|").replace("**", "").strip() for c in s.split("|")]


def parse_markdown_tables(text):
    """Extract all Markdown tables (index, start_line, headers, rows)."""
    lines = text.splitlines()
    tables = []
    i = 0
    while i < len(lines):
        if "|" in lines[i] and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1]):
            headers = _split_md_row(lines[i])
            start_line = i + 1
            rows = []
            j = i + 2
            while j < len(lines) and "|" in lines[j] and lines[j].strip().startswith("|"):
                cells = _split_md_row(lines[j])
                if len(cells) == len(headers):
                    rows.append({"line": j + 1, "raw": dict(zip(headers, cells))})
                j += 1
            tables.append({"index": len(tables), "start_line": start_line, "headers": headers, "rows": rows})
            i = j
        else:
            i += 1
    return tables


def _find_col(headers, query):
    q = (query or "").replace("**", "").strip().lower()
    exact = [h for h in headers if h.lower() == q]
    if len(exact) == 1:
        return exact[0], None
    if len(exact) > 1:
        return None, f"ambiguous exact match for {query!r}: {exact}"
    partial = [h for h in headers if q in h.lower()]
    if len(partial) == 1:
        return partial[0], None
    if len(partial) > 1:
        return None, f"ambiguous partial match for {query!r}: {partial}"
    return None, None


def audit_ratio_table(text, num_col, den_col, claimed_min=None, claimed_max=None, h_col=None, table_idx=None):
    """Compute num_col / den_col across all rows, tracking unverified rows and discrepancies."""
    doc_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    tables = parse_markdown_tables(text)
    candidates = []
    ambiguous = []
    for t in tables:
        if table_idx is not None and t["index"] != table_idx:
            continue
        nc, n_err = _find_col(t["headers"], num_col)
        dc, d_err = _find_col(t["headers"], den_col)
        if n_err or d_err:
            ambiguous.append({"table_index": t["index"], "errors": [e for e in (n_err, d_err) if e]})
            continue
        if nc and dc:
            candidates.append((t, nc, dc))
    if not candidates:
        status = "AMBIGUOUS_COLUMNS" if ambiguous else "UNVERIFIED_COLUMNS"
        return {"ok": False, "status": status, "doc_hash": doc_hash, "checked_rows": 0, "ambiguous": ambiguous}

    t, nc, dc = candidates[0]
    hc = None
    if h_col:
        hc, _ = _find_col(t["headers"], h_col)

    results = []
    exceptions = []
    unverified_rows = []
    for r in t["rows"]:
        raw = r["raw"]
        nv = parse_number(raw.get(nc))
        dv = parse_number(raw.get(dc))
        if nv is None or dv is None:
            unverified_rows.append({"line": r["line"], "reason": "non_numeric_cell", "num_raw": raw.get(nc), "den_raw": raw.get(dc)})
            continue
        if dv == 0:
            unverified_rows.append({"line": r["line"], "reason": "zero_denominator", "num_raw": raw.get(nc), "den_raw": raw.get(dc)})
            continue
        ratio = nv / dv
        rec = {
            "line": r["line"],
            "num": nv,
            "den": dv,
            "ratio_from_table": round(ratio, 6),
        }
        if hc:
            hv = parse_number(raw.get(hc))
            if hv and hv > 1:
                rec["h"] = hv
                rec["ratio_from_hlogh"] = round(nv / (hv * math.log(hv)), 6)
        out_of_range = False
        if claimed_min is not None and ratio < claimed_min:
            out_of_range = True
        if claimed_max is not None and ratio > claimed_max:
            out_of_range = True
        rec["out_of_range"] = out_of_range
        if out_of_range:
            exceptions.append(rec)
        results.append(rec)

    if exceptions:
        status = "DISCREPANCY"
        ok = False
    elif not results:
        status = "UNVERIFIED_EMPTY"
        ok = False
    elif unverified_rows:
        status = "PARTIAL_UNVERIFIED"
        ok = False
    else:
        status = "PASS"
        ok = True

    return {
        "ok": ok,
        "status": status,
        "doc_hash": doc_hash,
        "table_start_line": t["start_line"],
        "numerator_col": nc,
        "denominator_col": dc,
        "total_table_rows": len(t["rows"]),
        "checked_rows": len(results),
        "unverified_rows": unverified_rows,
        "exceptions": exceptions,
        "rows": results,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file", help="Markdown file path")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--num", default="")
    ap.add_argument("--den", default="")
    ap.add_argument("--min", type=float, default=None)
    ap.add_argument("--max", type=float, default=None)
    ap.add_argument("--hlogh-col", default=None)
    ap.add_argument("--table-idx", type=int, default=None)
    args = ap.parse_args()
    text = Path(args.file).read_text(encoding="utf-8")
    if args.list:
        for t in parse_markdown_tables(text):
            print(f"[{t['index']}] line {t['start_line']}: {t['headers']} ({len(t['rows'])} rows)")
        return
    res = audit_ratio_table(text, args.num, args.den, args.min, args.max, args.hlogh_col, args.table_idx)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
