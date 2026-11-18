import copy
from types import SimpleNamespace
import unittest

from scripts.evaluate_rag import check_case, compare_reports, run_suite, validate_suite


def evidence(clause="[0017]", incomplete=False):
    return {"version": "TEST2026", "citation": "E1", "unit_metadata": {
        "clause": clause, "clause_incomplete": incomplete, "pdf_pages": [4, 5]}}


class EvaluationTests(unittest.TestCase):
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
