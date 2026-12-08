#!/usr/bin/env python3
"""Zero-dependency unit tests for S-EVOLVE core modules (including P0 regression tests)."""
import unittest
from s_evolve import (
    extract_code_block,
    verify_python,
    parse_markdown_tables,
    audit_ratio_table,
    build_lean_code,
    extract_try_this,
)
from s_evolve.table_audit import parse_number


class TestSEvolveCore(unittest.TestCase):
    def test_extract_code_block(self):
        md = "Intro\n```python\nprint('PASS')\n```\nOutro"
        self.assertEqual(extract_code_block(md, "python"), "print('PASS')")

    def test_verify_python_pass_and_fail(self):
        r_ok = verify_python("print('PASS: 2+2=4')", timeout_s=5)
        self.assertTrue(r_ok["ok"])
        r_fail = verify_python("print('FAIL: mismatch')", timeout_s=5)
        self.assertFalse(r_fail["ok"])

    def test_extract_try_this_multiline_and_inline(self):
        out_next = "info: foo.lean:3:2: Try this:\n  [apply] exact Int.sq_emod_four_eq_one_of_odd h\n"
        self.assertEqual(extract_try_this(out_next), "exact Int.sq_emod_four_eq_one_of_odd h")
        out_same = "Try this: [apply] exact Nat.two_dvd_mul_add_one n\n"
        self.assertEqual(extract_try_this(out_same), "exact Nat.two_dvd_mul_add_one n")

    def test_build_lean_code_preserves_inner_have_by(self):
        body = "have h : n = n := by\n  rfl\nexact h\n"
        code = build_lean_code("import Mathlib", "theorem t (n : Nat) : n = n := by", body)
        self.assertIn("  have h : n = n := by\n    rfl\n  exact h\n", code)

    def test_build_lean_code_strips_outer_theorem_header(self):
        body = "theorem t (n : Nat) : n = n := by\n  have h : n = n := by rfl\n  exact h\n"
        code = build_lean_code("import Mathlib", "theorem t (n : Nat) : n = n := by", body)
        self.assertEqual(code.count("theorem t"), 1)
        self.assertIn("  have h : n = n := by rfl\n", code)

    def test_table_audit_parse_number_sci_and_frac(self):
        self.assertAlmostEqual(parse_number("1e-3"), 0.001, places=9)
        self.assertAlmostEqual(parse_number("-2.5E+2"), -250.0, places=9)
        self.assertAlmostEqual(parse_number("31/240"), 31.0 / 240.0, places=9)
        self.assertIsNone(parse_number("31/0"))
        self.assertIsNone(parse_number("approx 1.0"))

    def test_table_audit_discrepancy_is_not_ok_and_zero_den_flagged(self):
        md = (
            "| h | log\\|A\\| | log\\|B\\| |\n"
            "|---|---|---|\n"
            "| 10 | 81.91 | 10.0 |\n"
            "| 20 | 99.00 | 10.0 |\n"
            "| 30 | 10.00 | 0 |\n"
        )
        res = audit_ratio_table(md, num_col="log|A|", den_col="log|B|", claimed_min=8.0, claimed_max=8.5)
        self.assertFalse(res["ok"])
        self.assertEqual(res["status"], "DISCREPANCY")
        self.assertEqual(len(res["exceptions"]), 1)
        self.assertEqual(len(res["unverified_rows"]), 1)
        self.assertEqual(res["unverified_rows"][0]["reason"], "zero_denominator")


if __name__ == "__main__":
    unittest.main()
