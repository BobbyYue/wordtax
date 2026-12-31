"""Dependency, policy and bounded-repair controls use only fictional material."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_grader import Fixture, g


class CalendarAndArithmetic(unittest.TestCase):
    def test_year_chinese_leap_and_unsupported_are_distinct(self):
        parse = g.metrics.date_checks.parse
        for value in ("2006", "2026年10月20日", "2024-02-29", "2026年10月", "2026-10", "9999年12月31日"):
            self.assertEqual(parse(value)["status"], "valid", value)
        for value in ("2025-02-29", "2026年13月1日", "2026年2月30日", "0000"):
            self.assertEqual(parse(value)["status"], "invalid", value)
        for value in ("下周", "Q3", "尚待确认"):
            self.assertEqual(parse(value)["status"], "unsupported", value)

    def test_partial_dates_do_not_invent_an_order(self):
        module = g.metrics.date_checks
        self.assertEqual(module.order(module.parse("2025"), module.parse("2026年2月1日")), "consistent")
        self.assertEqual(module.order(module.parse("2026"), module.parse("2026年2月1日")), "unchecked")
        self.assertEqual(module.order(module.parse("2027"), module.parse("2026")), "conflict")

    def test_literal_arithmetic_is_computed_without_external_evidence(self):
        text = "5+7=12。5+7=13。8/0=0。"
        values = g.metrics.factual_checks.numeric_rows(text, [], [])["values"]
        self.assertEqual((values["matched"], values["mismatched"], values["undefined"]), (1, 1, 1))
        self.assertTrue(values["complete"])

    def test_missing_inventory_retains_calculation_but_not_false_completeness(self):
        row = g.metrics.factual_checks.numeric_rows("5+7=12", None, [])
        self.assertEqual(row["values"]["matched"], 1)
        self.assertFalse(row["values"]["complete"])
        self.assertEqual(row["state"], "partial")

    def test_code_and_explicit_exclusions_do_not_become_equations(self):
        text = "正文。\n\n```\n5+7=13\n```"
        masked = g.metrics.visible_mask(text)
        row = g.metrics.factual_checks.numeric_rows(text, [], [], masked)
        self.assertEqual(row["state"], "not_applicable")

    def test_arithmetic_reader_preserves_whole_equations_and_precedence(self):
        module = g.metrics.factual_checks
        self.assertEqual(module.numeric_rows("5 + 6 + 1 = 12", [], [])["values"]["matched"], 1)
        self.assertEqual(module.numeric_rows("5+7=12+3", [], [])["values"]["mismatched"], 1)
        self.assertEqual(module.numeric_rows("2+3*4=14", [], [])["values"]["matched"], 1)
        self.assertEqual(module.numeric_rows("合计5+7=12条", [], [])["values"]["matched"], 1)
        with self.assertRaises(ValueError):
            module.literal_value("__import__('os').getcwd()")

    def test_proposals_are_not_fabricated_external_support(self):
        module = g.metrics.factual_checks
        with self.assertRaises(ValueError):
            module.claim_kind({"kind": "author_proposal"})
        self.assertEqual(module.claim_kind({"kind": "author_proposal", "classification_reason": "SYNTHETIC proposed workflow"}), "author_proposal")
        self.assertEqual(module.event_facts([{"id": "e1", "basis": "unknown"}], [])["values"]["pending"], 1)
        self.assertEqual(module.event_facts([{"id": "e1", "basis": "internal"}], [])["values"]["pending"], 1)
        self.assertEqual(module.event_facts([{"id": "e1", "kind": "example", "classification_reason": "SYNTHETIC explicit teaching example"}], [])["state"], "not_applicable")


class ResourceAndSourceTests(unittest.TestCase):
    def test_noisy_source_and_access_denial_are_not_successful_evidence(self):
        for text in ("", "Request Rejected\nYour request was blocked", "Access Denied", "\ufffd" * 40):
            self.assertFalse(g.source_quality.inspect(text)["usable"])
        self.assertTrue(g.source_quality.inspect("This article explains how access controls work.")["usable"])

    def test_declared_html_encoding_and_error_page_detection(self):
        raw = '<html><meta charset="utf-8"><body><p>标准正文</p></body></html>'.encode()
        text, record = g.source_quality.extract(raw, "gb18030")
        self.assertIn("标准正文", text)
        self.assertTrue(record["usable"])
        self.assertEqual(record["encoding"], "utf-8")
        _, rejected = g.source_quality.extract(b"<html><body>Request Rejected</body></html>")
        self.assertFalse(rejected["usable"])

    def test_versioned_resources_load_without_a_fabricated_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            raw = "甲\n乙\n".encode()
            (base / "chars.txt").write_bytes(raw)
            config = {"wordlists": {"zh_char": {"path": "chars.txt", "sha256": hashlib.sha256(raw).hexdigest(),
                "version": "SYNTHETIC-1", "audience": "SYNTHETIC test", "permission_basis": "fictional fixture"}}}
            data, records, paths = g.measurement_resources.prepare("甲乙", "甲乙", config, base)
            self.assertEqual(data["wordlists"]["zh_char"]["entries"], ["甲", "乙"])
            self.assertEqual(records[0]["status"], "ready")
            self.assertEqual(paths, [(base / "chars.txt").resolve()])
            config["wordlists"]["zh_char"]["sha256"] = "changed"
            data, records, paths = g.measurement_resources.prepare("甲乙", "甲乙", config, base)
            self.assertNotIn("wordlists", data)
            self.assertEqual(records[0]["status"], "unavailable")

    def test_missing_model_does_not_download_or_claim_tokenization(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(g.measurement_resources.importlib.metadata, "version", side_effect=g.measurement_resources.importlib.metadata.PackageNotFoundError("SYNTHETIC absent")):
            data, records, _ = g.measurement_resources.prepare("甲乙", "甲乙", {"tokenizer": {"name": "jieba", "version": "SYNTHETIC"}}, Path(temp))
            self.assertEqual(data, {})
            self.assertEqual(records[0]["status"], "unavailable")

    def test_fake_fully_covered_page_still_requires_actual_bound_capture(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(temp)
            preflight = g.load(fixture.run / "measurement-preflight.json")
            self.assertEqual(next(r["state"] for r in preflight["metrics"] if r["id"] == "screen_chars"), "not_applicable")
            self.assertEqual(preflight["repair_limit"], 1)


class PolicyAndRepairTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.f = Fixture(temp.name)

    def stages(self, change=None):
        f = self.f
        free = {**f.head("reader-free"), "summary": "SYNTHETIC free response", "experience": {k: "SYNTHETIC experience" for k in ("entry", "body", "use")}}
        free_path = f.save("free.json", free)
        g.questions(argparse.Namespace(run=f.run, free_result=free_path))
        completion = f.completion()
        if change:
            change(completion)
        priority = g.load(f.run / "metrics.json")["review_signal_ids"]
        professional = {**f.head("professional"), "dimensions": f.dimensions(), "findings": [], "strengths": [], "limits": [],
            "measurement_completion": completion,
            "metric_review": {"groups": [{"signal_ids": priority, "decision": "retain", "reason": "SYNTHETIC candidate review"}] if priority else []}}
        reader = {**f.head("reader-tasks"), "free_response_sha256": g.digest(free_path.read_bytes()),
            "answers": [{"id": r["id"], "answer": r["expected"], "evidence": [f.quote]} for r in f.task["requirements"]]}
        return professional, reader

    def submit(self, p, r):
        return g.verdict_packet(argparse.Namespace(run=self.f.run, professional=self.f.save("p.json", p), reader=self.f.save("r.json", r)))

    def task_policy_run(self):
        f = self.f
        f.task["measurement_policy"] = g.measurement_policy.task_default(g.load(g.ROOT / "config/metric-standards.json"), "SYNTHETIC preregistered task scope")
        f.task_path.write_bytes(g.encoded(f.task))
        f.run = f.root / "task-scope-run"
        g.prepare(argparse.Namespace(task=f.task_path, artifact=f.candidate, run_dir=f.run, source=[f.source], original=[], presentation=[], benchmark=[]))
        f.manifest = g.load(f.run / "manifest.json")

    def test_task_score_and_diagnostic_missing_are_both_reported_end_to_end(self):
        self.task_policy_run()
        old = self.f.completion
        def completion():
            value = old()
            del value["inputs"]["wordlists"]["zh_char"]
            value["dispositions"]["zh_char"] = {"reason_code": "missing_input", "reason": "SYNTHETIC unavailable dictionary", "action": "Supply versioned entries"}
            return value
        self.f.completion = completion
        _, _, verdict = self.f.reviews()
        result = g.finish(argparse.Namespace(run=self.f.run, verdict=self.f.save("verdict.json", verdict)))
        self.assertEqual(result["overall_score"], 95)
        self.assertEqual(result["status"], "partial")
        grade = g.load(self.f.run / "grade.json")
        self.assertEqual(grade["quantitative_details"]["coverage"]["diagnostic_pending_ids"], ["zh_char"])
        self.assertEqual(next(r for r in grade["quantitative_details"]["rows"] if r["id"] == "zh_char")["assessment"], "needs_input")
        self.assertIn("诊断缺测", (self.f.run / "report.md").read_text())

    def test_required_missing_still_withholds_task_scope_score(self):
        self.task_policy_run()
        old = self.f.completion
        def completion():
            value = old()
            value["annotations"]["grammar"] = {"groups": [], "missing": {"reason_code": "missing_input", "reason": "SYNTHETIC unresolved syntax review", "action": "Review current sentences"}}
            return value
        self.f.completion = completion
        _, _, verdict = self.f.reviews()
        verdict.pop("overall_score")
        grade = g.calculate(self.f.run, self.f.manifest, verdict)
        self.assertIsNone(grade["overall_score"])
        self.assertIn("grammar", grade["quantitative_details"]["coverage"]["blocking_ids"])

    def test_method_and_execution_status_do_not_conflict(self):
        _, _, verdict = self.f.reviews()
        grade = g.calculate(self.f.run, self.f.manifest, verdict)
        row = next(r for r in grade["quantitative_details"]["rows"] if r["id"] == "sentence_zh")
        self.assertEqual(row["state"], "measured")
        self.assertEqual(row["method_state"], "partial")
        self.assertEqual(g.metric_report.status_display.execution(row), "已测完")
        self.assertEqual(g.metric_report.status_display.method(row), "程序统计")

    def test_initial_reader_wait_is_neither_complete_nor_an_expert_repair(self):
        p, _ = self.stages()
        details = g.metric_completion(self.f.run, self.f.manifest, p, g.metric_review(self.f.run, p))
        for key in ("reader_tasks", "all_required_answers", "reading_burden"):
            self.assertFalse(next(row for row in details["rows"] if row["id"] == key)["execution_complete"])
        repair = g.measurement_preflight.repairable(details, g.load(self.f.run / "measurement-preflight.json"), g.load(self.f.run / "metric-plan.json"))
        self.assertEqual(repair["candidates"], [])

    def test_language_consistency_does_not_assert_historical_truth(self):
        def change(c):
            c["inputs"]["events"] = [{"id": "event1", "span": {k: self.f.quote[k] for k in ("start", "end", "quote")},
                "event_time": None, "reference_time": None, "report_time": None, "status": "SYNTHETIC stated current decision", "condition": "SYNTHETIC stated condition", "basis": "unknown",
                "language_basis": {"rationale": "SYNTHETIC current tense is internally consistent while occurrence is unverified", "anchors": [{k: self.f.quote[k] for k in ("start", "end", "quote")}]}}]
            c["inventory_audits"]["events"]["groups"][0]["entry_ids"] = ["event1"]
            c["annotations"]["tense"] = {"groups": [{"unit_ids": ["E00001"], "status": "pass", "reason": "SYNTHETIC anchored language judgment"}]}
        p, _ = self.stages(change)
        details = g.metric_completion(self.f.run, self.f.manifest, p, g.metric_review(self.f.run, p))
        self.assertTrue(next(r for r in details["rows"] if r["id"] == "tense")["execution_complete"])
        self.assertFalse(next(r for r in details["rows"] if r["id"] == "event_facts")["execution_complete"])

    def test_nonfactual_proposal_cannot_be_reported_as_verified_fact(self):
        def change(c):
            c["inputs"]["claims"] = [{"id": "proposal1", "span": {k: self.f.quote[k] for k in ("start", "end", "quote")},
                "kind": "author_proposal", "classification_reason": "SYNTHETIC future method proposal", "source_index": None, "source_quote": None}]
            c["inventory_audits"]["claims"]["groups"][0]["entry_ids"] = ["proposal1"]
            c["annotations"]["claim_support"] = {"groups": [{"unit_ids": ["C00001"], "status": "not_applicable", "reason": "SYNTHETIC proposal not an external factual assertion"}]}
        p, _ = self.stages(change)
        details = g.metric_completion(self.f.run, self.f.manifest, p, g.metric_review(self.f.run, p))
        self.assertEqual(next(r for r in details["rows"] if r["id"] == "sources")["state"], "not_applicable")
        p["measurement_completion"]["annotations"]["claim_support"]["groups"][0]["status"] = "pass"
        with self.assertRaisesRegex(g.Blocked, "not counted as verified"):
            g.metric_completion(self.f.run, self.f.manifest, p, g.metric_review(self.f.run, p))

    def test_task_policy_cannot_waive_substantive_checks(self):
        catalog = g.load(g.ROOT / "config/metric-standards.json")
        task = copy.deepcopy(self.f.task)
        task["measurement_policy"] = g.measurement_policy.task_default(catalog, "SYNTHETIC reading task")
        self.assertIn("grammar", g.measurement_policy.freeze(task, catalog)["required_metrics"])
        task["measurement_policy"]["required_metrics"].remove("grammar")
        with self.assertRaisesRegex(ValueError, "cannot waive"):
            g.measurement_policy.freeze(task, catalog)

    def test_diagnostic_scope_is_separate_and_never_records_missing_as_pass(self):
        catalog = g.load(g.ROOT / "config/metric-standards.json")
        policy = g.measurement_policy.task_default(catalog, "SYNTHETIC reading task")
        result = g.measurement_policy.apply({"blocking_ids": ["zh_char", "grammar"]}, policy)
        self.assertEqual(result["blocking_ids"], ["grammar"])
        self.assertEqual(result["diagnostic_pending_ids"], ["zh_char"])
        self.assertEqual(result["pending_ids"], ["zh_char", "grammar"])

    def test_available_missing_work_gets_exactly_one_targeted_repair(self):
        def change(c):
            c["annotations"]["grammar"] = {"groups": [], "missing": {"reason_code": "missing_input", "reason": "SYNTHETIC unfinished annotations", "action": "Review bound sentence units"}}
        p, r = self.stages(change)
        result = self.submit(p, r)
        self.assertEqual(result["status"], "measurement-repair-required")
        packet = g.load(self.f.run / "packets/measurement-repair.json")
        self.assertEqual(packet["attempt"], 1)
        self.assertEqual([x["id"] for x in packet["candidates"]], ["grammar"])
        self.assertFalse((self.f.run / "packets/verdict.json").exists())
        self.assertEqual(self.submit(p, r)["status"], "measurement-repair-required")
        p["measurement_completion"] = self.f.completion()
        p["measurement_repair"] = {"packet_sha256": g.digest((self.f.run / "packets/measurement-repair.json").read_bytes()),
            "base_sha256": packet["base_sha256"], "results": [{"id": "grammar", "status": "completed", "reason": "SYNTHETIC annotation finished"}], "withdrawals": []}
        self.assertEqual(self.submit(p, r)["status"], "reviews-frozen")
        self.assertTrue((self.f.run / "reviews/measurement-repair.json").exists())

    def test_unavailable_resource_does_not_repeat_the_review(self):
        def change(c):
            del c["inputs"]["wordlists"]["zh_char"]
            c["dispositions"]["zh_char"] = {"reason_code": "missing_input", "reason": "SYNTHETIC unavailable wordlist", "action": "Supply authorized versioned entries"}
        p, r = self.stages(change)
        self.assertEqual(self.submit(p, r)["status"], "reviews-frozen")
        self.assertFalse((self.f.run / "packets/measurement-repair.json").exists())

    def test_repair_cannot_claim_completion_without_records(self):
        def change(c):
            c["annotations"]["grammar"] = {"groups": [], "missing": {"reason_code": "missing_input", "reason": "SYNTHETIC unfinished", "action": "Read sentences"}}
        p, r = self.stages(change)
        self.submit(p, r)
        packet = g.load(self.f.run / "packets/measurement-repair.json")
        p["measurement_repair"] = {"packet_sha256": g.digest((self.f.run / "packets/measurement-repair.json").read_bytes()), "base_sha256": packet["base_sha256"],
            "results": [{"id": "grammar", "status": "completed", "reason": "SYNTHETIC unsupported declaration"}], "withdrawals": []}
        with self.assertRaisesRegex(g.Blocked, "contradicts"):
            self.submit(p, r)


if __name__ == "__main__":
    unittest.main()
