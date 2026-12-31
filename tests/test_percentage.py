"""Matrix and protocol controls on synthetic records, not measured reader effects."""
import argparse
import copy
import json
from pathlib import Path
import tempfile
import unittest

from test_grader import Fixture, g


class PercentageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.f = Fixture(self.tmp.name)

    def check(self, value):
        return g.calculate(self.f.run, self.f.manifest, value)

    def test_all_ten_matrix_cells_are_selected_exactly(self):
        for completed, disclosure, expected in ((False, "misleading", 10), (False, "clear", 30),
                                                 (True, "misleading", 45), (True, "clear", 55)):
            with self.subTest(expected=expected):
                _, _, v = self.f.reviews()
                for index, item in enumerate(v["tasks"]):
                    item["status"] = "met" if completed and index == 0 else "failed"
                self.f.incomplete(v, disclosure=disclosure)
                v.pop("overall_score")
                self.assertEqual(self.check(v)["overall_score"], expected)
        for quality, path, expected in (("basic", "clear", 80), ("basic", "minor_friction", 75),
                                        ("basic", "material_barrier", 60), ("full", "clear", 95),
                                        ("full", "minor_friction", 85), ("full", "material_barrier", 70)):
            with self.subTest(expected=expected):
                _, _, v = self.f.reviews()
                v["ratings"]["completion_quality"] = self.f.assessment(quality)
                v["paths"]["body"]["status"] = path
                v.pop("overall_score")
                self.assertEqual(self.check(v)["overall_score"], expected)

    def test_tables_have_distinct_and_monotone_reference_points(self):
        rules = g.score_rules()
        incomplete = [score for row in rules["incomplete"].values() for score in row.values()]
        complete = [score for row in rules["complete"].values() for score in row.values()]
        self.assertEqual(len(set(incomplete + complete)), 10)
        for row in rules["incomplete"].values():
            self.assertLess(row["misleading"], row["clear"])
            self.assertLess(row["clear"], 60)
        for cost in rules["complete"]["full"]:
            self.assertGreater(rules["complete"]["full"][cost], rules["complete"]["basic"][cost])
        for row in rules["complete"].values():
            self.assertLess(row["material_barrier"], row["minor_friction"])
            self.assertLess(row["minor_friction"], row["clear"])

    def test_no_free_number_average_old_score_or_boolean(self):
        _, _, v = self.f.reviews()
        for number in (True, 4, 50, 94, 96, 95.0, 95.5):
            with self.subTest(number=number), self.assertRaises(g.Blocked):
                self.check({**v, "overall_score": number})
        v.pop("overall_score")
        self.assertEqual(self.check(v)["overall_score"], 95)

    def test_old_protocol_cannot_be_relabelled_as_percentage(self):
        _, _, v = self.f.reviews()
        with self.assertRaisesRegex(g.Blocked, "old scores"):
            self.check({**v, "schema_version": 1})
        for number in (1, 2, 3, 4, 86, 99):
            bad = copy.deepcopy(v)
            bad["dimensions"][0]["score"] = number
            with self.subTest(number=number), self.assertRaises(g.Blocked):
                self.check(bad)

    def test_missing_or_unsupported_observations_cannot_choose_a_score(self):
        _, _, v = self.f.reviews()
        for key in ("validity", "completion_quality", "failure_disclosure"):
            bad = copy.deepcopy(v)
            del bad["ratings"][key]
            with self.subTest(key=key), self.assertRaises(g.Blocked):
                self.check(bad)
        bad = copy.deepcopy(v)
        bad["ratings"]["completion_quality"]["evidence"] = [{"kind": "absence", "requirement_id": "decision", "scope": "all", "reason": "synthetic absent"}]
        with self.assertRaisesRegex(g.Blocked, "candidate evidence"):
            self.check(bad)

    def test_pending_judgment_is_not_wrong_or_a_low_score(self):
        _, _, v = self.f.reviews()
        v["ratings"]["validity"] = {"status": "unassessed", "rationale": "Need primary evidence", "evidence": []}
        v.pop("overall_score")
        result = self.check(v)
        self.assertIsNone(result["overall_score"])
        self.assertEqual(result["evaluation_status"], "partial")

    def test_finished_and_unfinished_branches_cannot_be_mixed(self):
        _, _, v = self.f.reviews()
        v["ratings"]["failure_disclosure"] = self.f.assessment("clear")
        with self.assertRaisesRegex(g.Blocked, "only when critical"):
            self.check(v)
        self.f.incomplete(v)
        v["ratings"]["completion_quality"] = self.f.assessment("full")
        v["tasks"][0]["status"] = "failed"
        with self.assertRaisesRegex(g.Blocked, "compensate"):
            self.check(v)

    def test_confirmed_critical_error_cannot_keep_valid_results(self):
        _, _, v = self.f.reviews()
        v["findings"] = [{"id": "F1", "reading_effect": "none", "root_cause": "SYNTHETIC critical fact", "dimension": "basis", "severity": "critical", "impact": "Wrong main result", "recommendation": "Check source", "evidence": [self.f.quote]}]
        next(d for d in v["dimensions"] if d["id"] == "basis")["score"] = 50
        with self.assertRaisesRegex(g.Blocked, "marked valid"):
            self.check(v)
        self.f.incomplete(v, validity="partly_invalid")
        v.pop("overall_score")
        self.assertEqual(self.check(v)["overall_score"], 55)
        v["ratings"]["validity"] = self.f.assessment("invalid")
        self.assertEqual(self.check(v)["overall_score"], 30)

    def test_major_qualification_limits_score_even_with_smooth_reading(self):
        _, _, v = self.f.reviews()
        v["findings"] = [{"id": "F1", "reading_effect": "none", "root_cause": "SYNTHETIC source overreach", "dimension": "basis", "severity": "material", "impact": "Unsupported secondary claim", "recommendation": "Narrow claim", "evidence": [self.f.quote]}]
        next(d for d in v["dimensions"] if d["id"] == "basis")["score"] = 70
        v.pop("overall_score")
        grade = self.check(v)
        self.assertEqual(grade["score_decision"]["matrix_score"], 95)
        self.assertEqual(grade["overall_score"], 70)
        self.assertIn("重要问题", grade["tier"])

    def test_dimension_scores_require_actual_issues_and_matching_severity(self):
        _, _, v = self.f.reviews()
        next(d for d in v["dimensions"] if d["id"] == "value")["score"] = 70
        with self.assertRaisesRegex(g.Blocked, "corresponding concrete finding"):
            self.check(v)
        v["findings"] = [{"id": "F1", "reading_effect": "none", "root_cause": "SYNTHETIC local detail", "dimension": "value", "severity": "minor", "impact": "Small gap", "recommendation": "Add definition", "evidence": [self.f.quote]}]
        with self.assertRaisesRegex(g.Blocked, "match the evidenced"):
            self.check(v)

    def test_zero_requires_no_usable_result_not_just_no_passed_task(self):
        _, _, v = self.f.reviews()
        for t in v["tasks"]:
            t["status"] = "failed"
        self.f.incomplete(v)
        v["overall_score"] = 0
        with self.assertRaises(g.Blocked):
            self.check(v)
        absence = [{"kind": "absence", "requirement_id": t["id"], "scope": "all", "reason": "SYNTHETIC no usable answer"} for t in v["tasks"]]
        v["ratings"]["zero_usable_content"] = {"status": "confirmed", "rationale": "No task-related result", "evidence": absence}
        v["findings"] = [{"id": "F1", "reading_effect": "none", "root_cause": "SYNTHETIC no useful content", "dimension": "value", "severity": "critical", "impact": "No question answered", "recommendation": "Restart from material", "evidence": absence}]
        next(d for d in v["dimensions"] if d["id"] == "value")["score"] = 0
        v["ratings"]["validity"] = self.f.assessment("invalid")
        self.assertEqual(self.check(v)["overall_score"], 0)

    def test_false_zero_with_only_partial_absence_evidence_is_rejected(self):
        _, _, v = self.f.reviews()
        v["ratings"]["zero_usable_content"] = {"status": "confirmed", "rationale": "SYNTHETIC false zero", "evidence": [self.f.quote]}
        with self.assertRaises(g.Blocked):
            self.check(v)

    def test_empty_extraction_needs_explicit_confirmation(self):
        with self.assertRaises(g.Blocked):
            g.extract(Path("empty.md"), b"")
        self.assertEqual(g.extract(Path("empty.md"), b"", allow_empty=True), "")

    def test_full_mark_cannot_be_awarded_without_prepared_reference(self):
        _, _, v = self.f.reviews()
        v["overall_score"] = 100
        with self.assertRaisesRegex(g.Blocked, "preconfirmed|frozen full-mark"):
            self.check(v)
        v["overall_score"] = 95
        v["dimensions"][0]["score"] = 100
        with self.assertRaisesRegex(g.Blocked, "preconfirmed"):
            self.check(v)

    def test_reference_must_be_declared_and_bound_before_reviews(self):
        task = copy.deepcopy(self.f.task)
        task["full_mark"] = {"basis": "user", "approval_reference": "synthetic approval", "criteria": [{"id": "correct", "description": "Correct result"}]}
        path = self.f.save("max-task.json", task)
        args = argparse.Namespace(task=path, artifact=self.f.candidate, run_dir=Path(self.tmp.name) / "max-run", source=[], original=[], presentation=[], benchmark=[])
        with self.assertRaisesRegex(g.Blocked, "supplied together"):
            g.prepare(args)

    def test_full_mark_comparison_requires_both_sides_for_every_criterion(self):
        _, _, v = self.f.reviews()
        manifest = copy.deepcopy(self.f.manifest)
        manifest["task"]["full_mark"] = {"basis": "user", "approval_reference": "synthetic", "criteria": [{"id": "one", "description": "one"}]}
        relative = "inputs/99-reference.md"
        (self.f.run / relative).write_text("可用参照", encoding="utf-8")
        manifest["files"].append({"role": "benchmark", "snapshot": relative})
        v["full_mark_checks"] = [{"id": "one", "status": "met", "rationale": "Actual comparison", "evidence": [self.f.quote]}]
        with self.assertRaisesRegex(g.Blocked, "both candidate"):
            g.full_mark_checks(self.f.run, manifest, v)
        v["full_mark_checks"][0]["evidence"].append({"kind": "quote", "file": relative, "start": 0, "end": 4, "quote": "可用参照"})
        g.full_mark_checks(self.f.run, manifest, v)
        del v["full_mark_checks"][0]["evidence"][0]
        with self.assertRaises(g.Blocked):
            g.full_mark_checks(self.f.run, manifest, v)

    def test_professional_and_reader_packets_keep_new_rules_isolated(self):
        p, _ = g.packet(self.f.run, "professional")
        r, _ = g.packet(self.f.run, "reader-free")
        self.assertEqual(p["score_rules"]["complete"]["full"]["clear"], 95)
        for key in ("score_rules", "full_mark", "public_language", "rating_contract"):
            self.assertNotIn(key, r)
        self.f.reviews()
        v, _ = g.packet(self.f.run, "verdict")
        self.assertEqual(v["rating_contract"], g.RATING_CONTRACT)

    def test_reader_report_hides_execution_metadata_and_uses_percentage(self):
        _, _, v = self.f.reviews()
        v["limits"] = ["packet_sha256=PRIVATE-METADATA; context_id=internal-id"]
        v["reader_limits"] = ["仅评价正文，未检查页面排版。"]
        v.pop("overall_score")
        grade = self.check(v)
        report = g.report(grade).decode()
        self.assertIn("95/100", report)
        self.assertIn("仅评价正文", report)
        for internal in ("PRIVATE-METADATA", "context_id", "schema_version", "主档", "评分锚点"):
            self.assertNotIn(internal, report)
        self.assertNotRegex(report, r"\*\*\d+/4(?:\D|$)")

    def test_declared_unknown_answer_can_be_fully_correct(self):
        _, _, v = self.f.reviews()
        self.assertEqual(v["tasks"][1]["status"], "met")
        self.assertIn("待定", v["tasks"][1]["reader_answer_quote"])
        self.assertEqual(self.check(v)["overall_score"], 95)

    def test_profile_specific_reading_is_not_an_automatic_reading_penalty(self):
        for profile in ("literary", "creative", "message"):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory() as tmp:
                f = Fixture(tmp, profile=profile)
                _, _, v = f.reviews()
                self.assertEqual(g.calculate(f.run, f.manifest, v)["overall_score"], 95)

    def test_full_mark_happy_path_uses_frozen_reference_and_verifies(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp, full_mark=True)
            _, _, v = f.reviews()
            relative = next(x["snapshot"] for x in f.manifest["files"] if x["role"] == "benchmark")
            v["full_mark_checks"] = [{"id": "condition", "status": "met", "rationale": "SYNTHETIC verified comparison",
                "evidence": [f.quote, {**f.quote, "file": relative}]}]
            v["overall_score"] = 100
            g.finalize(argparse.Namespace(run=f.run, verdict=f.save("max-verdict.json", v)))
            self.assertEqual(g.verify(argparse.Namespace(run=f.run))["overall_score"], 100)
            free, _ = g.packet(f.run, "reader-free")
            self.assertNotIn("SYNTHETIC pre-approved comparison", json.dumps(free))
            self.assertNotIn("approved-reference", json.dumps(free))

    def test_approved_reference_cannot_override_actual_reading_problems(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp, full_mark=True)
            _, _, v = f.reviews()
            relative = next(x["snapshot"] for x in f.manifest["files"] if x["role"] == "benchmark")
            v["full_mark_checks"] = [{"id": "condition", "status": "met", "rationale": "SYNTHETIC comparison",
                "evidence": [f.quote, {**f.quote, "file": relative}]}]
            v["overall_score"] = 100
            v["paths"]["body"]["status"] = "minor_friction"
            with self.assertRaisesRegex(g.Blocked, "Full marks require"):
                g.calculate(f.run, f.manifest, v)

    def test_noncritical_missing_answer_prevents_full_completion(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp, extra_requirement=True)
            _, _, v = f.reviews()
            v["tasks"][-1]["status"] = "partial"
            with self.assertRaisesRegex(g.Blocked, "noncritical"):
                g.calculate(f.run, f.manifest, v)
            v["ratings"]["completion_quality"] = f.assessment("basic")
            v["overall_score"] = 80
            self.assertEqual(g.calculate(f.run, f.manifest, v)["overall_score"], 80)

    def test_hard_requirement_failure_is_not_hidden_by_correct_reader_answers(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp, constraint=True)
            _, _, v = f.reviews()
            v["constraints"][0]["status"] = "failed"
            with self.assertRaisesRegex(g.Blocked, "marked valid"):
                g.calculate(f.run, f.manifest, v)
            f.incomplete(v, validity="partly_invalid")
            v["overall_score"] = 55
            self.assertEqual(g.calculate(f.run, f.manifest, v)["overall_score"], 55)

    def test_zero_is_rejected_when_a_usable_critical_result_exists(self):
        _, _, v = self.f.reviews()
        v["tasks"][0]["status"] = "failed"
        self.f.incomplete(v, validity="partly_invalid")
        absence = [{"kind": "absence", "requirement_id": t["id"], "scope": "all", "reason": "SYNTHETIC claimed absence"} for t in v["tasks"]]
        v["findings"] = [{"id": "F1", "reading_effect": "none", "root_cause": "SYNTHETIC bad zero", "dimension": "value", "severity": "critical", "impact": "SYNTHETIC", "recommendation": "SYNTHETIC", "evidence": absence}]
        next(d for d in v["dimensions"] if d["id"] == "value")["score"] = 0
        v["ratings"]["zero_usable_content"] = {"status": "confirmed", "rationale": "SYNTHETIC bad zero", "evidence": absence}
        v["overall_score"] = 0
        with self.assertRaisesRegex(g.Blocked, "no usable critical"):
            self.check(v)

    def test_reading_cost_and_quality_never_get_averaged(self):
        _, _, v = self.f.reviews()
        v["ratings"]["completion_quality"] = self.f.assessment("basic")
        v["paths"]["use"]["status"] = "material_barrier"
        v["overall_score"] = 60
        self.assertEqual(self.check(v)["overall_score"], 60)
        v["overall_score"] = 90
        with self.assertRaises(g.Blocked):
            self.check(v)

    def test_old_real_run_is_rejected_not_mutated(self):
        original = g.load(self.f.run / "manifest.json")
        with unittest.mock.patch.object(g, "implementation", return_value="new-implementation"):
            with self.assertRaisesRegex(g.Blocked, "implementation changed"):
                g.read_run(self.f.run)
        self.assertEqual(original, g.load(self.f.run / "manifest.json"))

    def test_confirmed_empty_can_receive_zero_without_invented_language_defects(self):
        root = Path(self.tmp.name)
        task = copy.deepcopy(self.f.task)
        task["confirmed_empty"] = True
        task_path = self.f.save("empty-task.json", task)
        artifact = root / "actually-empty.md"
        artifact.write_text("", encoding="utf-8")
        run = root / "empty-run"
        g.prepare(argparse.Namespace(task=task_path, artifact=artifact, run_dir=run, source=[], original=[], presentation=[], benchmark=[]))
        manifest = g.load(run / "manifest.json")
        def head(role):
            return {"schema_version": g.SCHEMA_VERSION, "role": role, "packet_sha256": g.packet(run, role)[1],
                    "artifact_sha256": manifest["artifact_sha256"],
                    "context_id": "synthetic-empty-reader" if role.startswith("reader") else "synthetic-empty-professional"}
        absence = [{"kind": "absence", "requirement_id": r["id"], "scope": "verified empty artifact", "reason": "No text in the actual supplied file"} for r in task["requirements"]]
        dims = [{"id": name, "status": "scored" if name == "value" else "not_applicable",
                 "score": 0 if name == "value" else None, "rationale": "Actual empty content; no language or structure to diagnose",
                 "evidence": absence if name == "value" else []} for name in sorted(g.DIMENSIONS)]
        issue = {"id": "empty", "reading_effect": "none", "root_cause": "No content", "dimension": "value", "severity": "critical",
                 "impact": "No reader task can be answered", "recommendation": "Provide the actual text", "evidence": absence}
        free = {**head("reader-free"), "summary": "没有正文可读。", "experience": {"entry": "空白", "body": "没有内容", "use": "无法回答问题"}}
        free_path = self.f.save("empty-free.json", free)
        g.questions(argparse.Namespace(run=run, free_result=free_path))
        expert = {**head("professional"), "dimensions": dims, "findings": [issue], "strengths": [], "limits": [], "metric_review": {"groups": []}}
        empty_fixture = copy.copy(self.f)
        empty_fixture.run, empty_fixture.text, empty_fixture.task, empty_fixture.manifest = run, "", task, manifest
        expert["measurement_completion"] = empty_fixture.completion()
        reader = {**head("reader-tasks"), "free_response_sha256": g.digest(free_path.read_bytes()),
                  "answers": [{"id": r["id"], "answer": "文中没有说明。", "evidence": [absence[i]]} for i, r in enumerate(task["requirements"])]}
        g.verdict_packet(argparse.Namespace(run=run, professional=self.f.save("empty-expert.json", expert), reader=self.f.save("empty-reader.json", reader)))
        observation = lambda state: {"status": state, "rationale": "Confirmed empty artifact", "evidence": absence}
        verdict = {**head("verdict"), "dimensions": dims, "findings": [issue], "strengths": [], "limits": [], "withdrawals": [],
                   "tasks": [{"id": r["id"], "status": "failed", "reader_answer_quote": "文中没有说明。", "rationale": "No text", "evidence": [absence[i]]} for i, r in enumerate(task["requirements"])],
                   "paths": {key: {"status": "blocked", "rationale": "Actually blank", "evidence": absence} for key in ("entry", "body", "use")},
                   "constraints": [], "overall_score": 0, "overall_reason": "当前稿为空白，尚无可用内容。", "reader_limits": [],
                   "ratings": {"validity": observation("invalid"), "completion_quality": observation("not_applicable"),
                               "failure_disclosure": observation("not_applicable"), "zero_usable_content": observation("confirmed")}}
        g.finalize(argparse.Namespace(run=run, verdict=self.f.save("empty-verdict.json", verdict)))
        self.assertEqual(g.verify(argparse.Namespace(run=run))["overall_score"], 0)


if __name__ == "__main__":
    unittest.main()
