"""Fictional controls for scope, provenance and collection closure."""
import argparse
import copy
import hashlib
import tempfile
import unittest
from pathlib import Path

from test_grader import Fixture, g


class GapImpactTests(unittest.TestCase):
    def setUp(self):
        self.task = {"measurement_policy": {"mode": "task"}, "requirements": [
            {"id": "decision", "critical": True}, {"id": "detail", "critical": False}]}
        self.row = {"id": "sources", "values": {"bound": 1, "denominator": 2, "complete": False},
                    "missing": {"reason": "SYNTHETIC historical detail not retrieved"}}
        self.details = {"rows": [self.row], "coverage": {"blocking_ids": ["sources"], "pending_ids": ["sources"]}}
        self.group = {"metrics": [{"id": "sources", "sha256": g.gap_impact.fingerprint(self.row)}],
            "cause": "reviewer_unavailable", "rationale": "SYNTHETIC gap is an ancillary date, not the release decision",
            "requirements": [{"id": "decision", "status": "judged", "rationale": "SYNTHETIC current decision is documented", "evidence": [{"quote": "待审批"}]},
                             {"id": "detail", "status": "unresolved", "rationale": "SYNTHETIC historical date unavailable", "evidence": []}]}
        self.value = {"tasks": [{"id": "decision", "status": "met"}, {"id": "detail", "status": "unassessed"}],
                      "gap_impact": {"groups": [self.group]}}

    def apply(self):
        return g.gap_impact.apply(self.details, self.task, self.value, lambda e: self.assertTrue(e))

    def test_noncritical_unavailable_fact_retains_gap_but_allows_scoped_score(self):
        result = self.apply()
        self.assertEqual(result["coverage"]["blocking_ids"], [])
        self.assertEqual(result["coverage"]["pending_ids"], ["sources"])
        self.assertEqual(result["coverage"]["scoped_pending_ids"], ["sources"])

    def test_unresolved_critical_fact_still_blocks(self):
        self.group["requirements"][0]["status"] = "unresolved"
        self.value["tasks"][0]["status"] = "unassessed"
        self.assertEqual(self.apply()["coverage"]["blocking_ids"], ["sources"])

    def test_cannot_waive_an_unassessed_critical_task(self):
        self.value["tasks"][0]["status"] = "unassessed"
        with self.assertRaises(ValueError): self.apply()

    def test_strict_audit_cannot_waive_missing_checks(self):
        self.task["measurement_policy"]["mode"] = "strict"
        with self.assertRaises(ValueError): self.apply()

    def test_stale_missing_row_and_omitted_requirements_are_rejected(self):
        self.row["values"]["bound"] = 0
        with self.assertRaises(ValueError): self.apply()
        self.row["values"]["bound"] = 1
        self.group["requirements"].pop()
        with self.assertRaises(ValueError): self.apply()

    def test_critical_errors_still_have_the_original_score_ceiling(self):
        result = g.scoring.select_score(g.score_rules(), critical_states=["partial"], other_states=[],
            path_states=["clear"], severities=["critical"], failed_constraint=False, validity="partly_invalid",
            quality="not_applicable", disclosure="misleading", unknown=False)
        self.assertLessEqual(result["score"], 55)


class PageMonitorTests(unittest.TestCase):
    def setUp(self):
        self.text = "SYNTHETIC page"
        self.plan = {"text_sha256": hashlib.sha256(self.text.encode()).hexdigest(),
                     "visual_inventory": {"items": [{"id": "table1", "kind": "sheet"}]}}
        self.record = {"plan_sha256": "synthetic-plan-hash", "attempt": 1, "stopping_reason": "SYNTHETIC collection accounted for",
            "checks": [{"id": key, "status": "observed", "basis": "SYNTHETIC actual observation", "presentation_indexes": [0]}
                       for key in g.page_monitor.required_checks(self.plan)]}
        self.record["checks"][-1]["columns"] = {"total": 4, "observed_ranges": [[1, 2], [3, 4]]}

    def inspect(self):
        return g.page_monitor.inspect(self.plan, self.record, self.text, ["SYNTHETIC screenshot"])

    def test_full_column_coverage_is_required_not_scroll_bottom(self):
        self.assertTrue(self.inspect()["complete"])
        self.record["checks"][-1]["columns"]["observed_ranges"] = [[1, 2]]
        with self.assertRaisesRegex(ValueError, "right-hand"): self.inspect()

    def test_cannot_remove_an_unobserved_table_or_fold_check(self):
        self.record["checks"].pop()
        with self.assertRaises(ValueError): self.inspect()

    def test_incomplete_is_explicitly_closed_not_falsely_complete(self):
        self.record["checks"][-1].update(status="incomplete", next_action="SYNTHETIC inspect right half")
        result = self.inspect()
        self.assertTrue(result["closed"])
        self.assertFalse(result["complete"])
        self.assertEqual(len(result["gaps"]), 1)

    def test_no_more_than_one_targeted_recovery(self):
        self.record["attempt"] = 3
        with self.assertRaises(ValueError): self.inspect()

    def test_native_tables_are_not_lost_when_resource_inventory_has_only_embeds(self):
        self.plan["blocks"] = [{"id": "native1", "type": "table", "start": 0, "end": len(self.text)}]
        checks = g.page_monitor.required_checks(self.plan)
        self.assertIn("native1:view", checks)
        self.assertIn("native1:horizontal", checks)
        with self.assertRaises(ValueError): self.inspect()


class DerivedEvidenceTests(unittest.TestCase):
    def test_source_bound_recalculation_needs_no_verbatim_summary(self):
        source = "SYNTHETIC completed=12; total=20"
        leaf = lambda word: {"source_index": 0, "start": source.index(word), "end": source.index(word) + len(word), "quote": word}
        proof = {"expression": {"operation": "percentage", "operands": [leaf("12"), leaf("20")]},
                 "result": "60.0", "precision": 1, "population": "SYNTHETIC same batch", "unit": "percent", "basis": "completed / total * 100"}
        self.assertEqual(g.metrics.factual_checks.derived(proof, [source])["status"], "match")
        proof["result"] = "61.0"
        self.assertEqual(g.metrics.factual_checks.derived(proof, [source])["status"], "mismatch")
        proof["expression"]["operands"][0]["quote"] = "13"
        with self.assertRaises(ValueError): g.metrics.factual_checks.derived(proof, [source])

    def test_policy_reassessment_does_not_allow_changed_goals(self):
        old = {"artifact_sha256": "same", "task": {"goal": "same", "measurement_policy": {"mode": "strict"}}, "files": []}
        new = copy.deepcopy(old)
        new["task"]["measurement_policy"] = {"mode": "task"}
        with self.assertRaises(ValueError): g.continuation.mapping(old, new)
        g.continuation.mapping(old, new, "SYNTHETIC authorized policy correction")
        new["task"]["goal"] = "new"
        with self.assertRaises(ValueError): g.continuation.mapping(old, new, "SYNTHETIC correction")

    def test_completed_professional_judgment_does_not_require_page_geometry(self):
        with tempfile.TemporaryDirectory() as temp:
            f = Fixture(temp, presentation="available")
            completion = f.completion()
            del completion["inputs"]["geometry"]
            for key in ("screen_chars", "block_lines", "screens", "line_chars", "spacing", "visual_obstacles"):
                completion["dispositions"][key] = {"reason_code": "missing_input", "reason": "SYNTHETIC geometry unavailable", "action": "SYNTHETIC collect geometry"}
            priority = g.load(f.run / "metrics.json")["review_signal_ids"]
            value = {"measurement_completion": completion, "findings": [], "metric_review": {"groups": [
                {"signal_ids": priority, "decision": "retain", "reason": "SYNTHETIC candidate review"}] if priority else []}}
            details = g.metric_completion(f.run, f.manifest, value, g.metric_review(f.run, value))
            professional = next(r for r in details["rows"] if r["id"] == "professional_checks")
            self.assertTrue(professional["execution_complete"])
            self.assertFalse(next(r for r in details["rows"] if r["id"] == "screen_chars")["execution_complete"])

    def test_scoped_score_with_noncritical_weakness_is_sealed_and_verified(self):
        with tempfile.TemporaryDirectory() as temp:
            f = Fixture(temp, extra_requirement=True)
            f.task["measurement_policy"] = g.measurement_policy.task_default(g.load(g.ROOT / "config/metric-standards.json"), "SYNTHETIC frozen task scope")
            f.task_path.write_bytes(g.encoded(f.task))
            f.run = Path(temp) / "scoped-run"
            g.prepare(argparse.Namespace(task=f.task_path, artifact=f.candidate, run_dir=f.run,
                source=[f.source], original=[], presentation=[], benchmark=[]))
            f.manifest = g.load(f.run / "manifest.json")
            _, _, verdict = f.reviews()
            verdict.pop("overall_score")
            verdict["tasks"][-1].update(status="partial", rationale="SYNTHETIC ancillary explanation is present but incomplete")
            verdict["ratings"]["completion_quality"] = f.assessment("basic")
            g.finish(argparse.Namespace(run=f.run, verdict=f.save("scoped-verdict.json", verdict)))
            self.assertEqual(g.load(f.run / "grade.json")["overall_score"], 80)
            self.assertEqual(g.verify(argparse.Namespace(run=f.run))["status"], "verified")

    def test_visual_gap_cannot_be_scoped_without_collection_closure(self):
        task = {"measurement_policy": {"mode": "task"}, "requirements": [{"id": "x", "critical": True}]}
        row = {"id": "visual_obstacles", "values": {"uncertain": 1}}
        data = {"rows": [row], "coverage": {"blocking_ids": ["visual_obstacles"]}}
        value = {"tasks": [{"id": "x", "status": "met"}], "gap_impact": {"groups": [{
            "metrics": [{"id": "visual_obstacles", "sha256": g.gap_impact.fingerprint(row)}],
            "cause": "reviewer_unavailable", "rationale": "SYNTHETIC missing page", "requirements": [
                {"id": "x", "status": "judged", "rationale": "SYNTHETIC known text", "evidence": ["synthetic"]}]}]}}
        with self.assertRaisesRegex(ValueError, "page-acquisition"):
            g.gap_impact.apply(data, task, value, lambda e: None)
