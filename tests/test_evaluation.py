import copy
import io
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import zipfile

from scripts.evaluate_rag import alias_suite, check_case, compare_reports, run_suite, validate_suite
from scripts.evaluate_revision import verify_snapshot


def evidence(clause="[0017]", incomplete=False):
    return {"version": "TEST2026", "citation": "E1", "unit_metadata": {
        "clause": clause, "clause_incomplete": incomplete, "pdf_pages": [4, 5]}}


class EvaluationTests(unittest.TestCase):
    def test_reused_committed_snapshot_must_match_files_not_just_revision_marker(self):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("rag_system/__init__.py", b"# synthetic fixture\n")
        with tempfile.TemporaryDirectory(prefix="rag-snapshot-test-") as directory:
            snapshot = Path(directory)
            (snapshot / "rag_system").mkdir()
            path = snapshot / "rag_system/__init__.py"
            path.write_bytes(b"# synthetic fixture\n")
            verify_snapshot(snapshot, archive.getvalue())
            path.write_bytes(b"# modified fixture\n")
            with self.assertRaises(ValueError): verify_snapshot(snapshot, archive.getvalue())
            path.write_bytes(b"# synthetic fixture\n")
            (snapshot / "rag_system/extra.py").write_text("# extra fixture", encoding="utf-8")
            with self.assertRaises(ValueError): verify_snapshot(snapshot, archive.getvalue())

    def test_multi_document_groups_cannot_be_satisfied_by_one_source(self):
        checks = check_case({"required_evidence": [
            {"source": "TEST2026", "clauses": ["[0017]"]},
            {"source": "OTHER", "clauses": ["[0017]"]}]}, {"evidence": [evidence()]}, False)
        self.assertTrue(checks[0]["passed"])
        self.assertFalse(checks[1]["passed"])

    def test_excerpt_mode_is_only_accepted_when_explicitly_allowed(self):
        case = {"source": "TEST2026", "required_groups": [["[0017]"]]}
        result = {"evidence": [evidence()], "mode": "原文摘录", "answer": "[E1] 软件模拟原文。"}
        default = check_case(case, result, True)
        allowed = check_case({**case, "allowed_modes": ["原文摘录"]}, result, True)
        self.assertFalse(next(c["passed"] for c in default if c["check"] == "generation_or_missing_evidence"))
        self.assertTrue(all(c["passed"] for c in allowed))

    def test_query_aliases_preserve_golds_without_mutating_original_suite(self):
        suite = {"id": "synthetic", "sources": {}, "cases": [{"id": "T1", "group": "g", "source": "CN123456789B",
                 "question": "CN123456789B第1段", "required_groups": [["[0001]"]]}]}
        original = copy.deepcopy(suite)
        variants = alias_suite(suite)
        self.assertEqual(suite, original)
        self.assertEqual(len(variants["cases"]), 3)
        for case in variants["cases"]:
            self.assertEqual(case["source"], "CN123456789B")
            self.assertEqual(case["required_groups"], [["[0001]"]])
            self.assertEqual(case["derived_from"], "T1")

    def test_missing_required_group_and_incomplete_clause_are_failures(self):
        case = {"source": "TEST2026", "required_groups": [["[0017]"], ["[0033]"]]}
        checks = check_case(case, {"evidence": [evidence(incomplete=True)]}, False)
        self.assertFalse(next(c for c in checks if c["check"] == "required_group_1")["passed"])
        self.assertFalse(next(c for c in checks if c["check"] == "required_group_2")["passed"])

    def test_refusal_is_not_automatically_passed_when_generation_was_not_run(self):
        self.assertIsNone(check_case({"expect_refusal": True}, {"evidence": []}, False)[0]["passed"])

    def test_matching_clause_from_wrong_version_does_not_count(self):
        checks = check_case({"source": "WRONG", "required_groups": [["[0017]"]]}, {"evidence": [evidence()]}, False)
        self.assertFalse(all(c["passed"] for c in checks))

    def test_comparison_rejects_different_suite_or_source_snapshot(self):
        baseline = {"suite_sha256": "s", "snapshot_sha256": "d", "generated": False, "cases": []}
        for key in ("suite_sha256", "snapshot_sha256", "generated"):
            changed = copy.deepcopy(baseline)
            changed[key] = "changed"
            with self.assertRaises(ValueError): compare_reports(changed, baseline)

    def test_comparison_reports_regressions_and_improvements_separately(self):
        base = {"suite_sha256": "s", "snapshot_sha256": "d", "generated": False,
                "cases": [{"id": "a", "passed": True}, {"id": "b", "passed": False}, {"id": "c", "passed": None}]}
        after = {**base, "cases": [{"id": "a", "passed": False}, {"id": "b", "passed": True}, {"id": "c", "passed": None}]}
        self.assertEqual(compare_reports(after, base), {"regressions": ["a"], "improved": ["b"], "check_regressions": []})

    def test_failing_case_cannot_hide_a_new_check_regression(self):
        base = {"suite_sha256": "s", "snapshot_sha256": "d", "generated": False,
                "cases": [{"id": "a", "passed": False, "checks": [{"check": "source", "passed": True}, {"check": "count", "passed": False}]}]}
        after = {**base, "cases": [{"id": "a", "passed": False, "checks": [{"check": "source", "passed": False}, {"check": "count", "passed": True}]}]}
        self.assertEqual(compare_reports(after, base)["check_regressions"], [{"id": "a", "check": "source"}])

    def test_changing_model_configuration_invalidates_direct_comparison(self):
        base = {"suite_sha256": "s", "snapshot_sha256": "d", "generated": False, "cases": [], "config": {"llm": {"model": "a"}}}
        with self.assertRaises(ValueError):
            compare_reports({**base, "config": {"llm": {"model": "b"}}}, base)

    def test_mid_run_changes_or_different_model_digests_cannot_be_compared(self):
        base = {"suite_sha256": "s", "snapshot_sha256": "d", "generated": True,
                "cases": [], "run_consistent": True, "model_signatures": {"answer": "weights-a"}}
        for changed in ({**base, "run_consistent": False}, {**base, "model_signatures": {"answer": "weights-b"}}):
            with self.assertRaises(ValueError): compare_reports(changed, base)

    def test_invalid_suite_never_counts_as_an_empty_success(self):
        with self.assertRaises(ValueError): validate_suite({"cases": [], "sources": {}}, [])
        suite = {"sources": {"TEST2026": "sha"}, "cases": [{"id": "a", "required_groups": [["[0017]"]], "source": "TEST2026"}]}
        with self.assertRaises(ValueError): validate_suite(suite, [])

    def test_unrun_refusal_is_pending_in_aggregate(self):
        suite = {"id": "fixture", "sources": {}, "cases": [
            {"id": "a", "group": "negative", "question": "仅用于软件测试", "expect_refusal": True}]}
        rag = SimpleNamespace(repository=SimpleNamespace(published_units=lambda: []),
                              ask=lambda *a, **kw: {"evidence": []})
        result = run_suite(rag, suite, generated=False)
        self.assertEqual((result["passed"], result["failed"], result["pending"]), (0, 0, 1))
