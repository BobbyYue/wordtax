"""Synthetic control tests, not proof of model quality or authentic identities."""
import argparse
import copy
import importlib.util
import json
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("grader", ROOT / "scripts/grader.py")
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)


class Fixture:
    def __init__(self, root, profile="functional", presentation="not_applicable", full_mark=False, constraint=False, extra_requirement=False, candidate_text=None, human_evaluation=False):
        self.root = Path(root)
        self.candidate = self.root / "candidate.md"
        self.candidate.write_text(candidate_text if candidate_text is not None else "当前暂不发布。回滚演练尚未完成。补齐记录后再评审，日期待定。\n必要解释清楚，可按需查阅。", encoding="utf-8")
        self.source = self.root / "source.txt"
        self.source.write_text("回滚演练未完成，补齐后再评审。日期待定。", encoding="utf-8")
        self.task = {"profile": profile, "stage": "final", "genre": "测试文稿", "scope": "全文文字",
            "goal": "确认暂不发布且日期待定", "reader_goal": "判断当前发布状态、条件和时间",
            "reader": {"background": "理解业务，不知道项目约定", "language": "zh-CN"},
            "basis": "user", "presentation": presentation, "author_context_ids": ["synthetic-author-context"],
            "requirements": [{"id": "decision", "question": "当前能否发布，缺什么条件？", "expected": "当前暂不发布，回滚演练未完成", "critical": True, "basis": "supplied_material"},
                             {"id": "date", "question": "日期是否确定？", "expected": "日期待定", "critical": True, "basis": "supplied_material"}],
            "constraints": []}
        if human_evaluation:
            self.task["human_evaluation"] = True
        if full_mark:
            self.task["full_mark"] = {"basis": "user", "approval_reference": "SYNTHETIC pre-approved comparison",
                "criteria": [{"id": "condition", "description": "Preserve the synthetic release condition"}]}
        if constraint:
            self.task["constraints"] = [{"id": "format", "description": "SYNTHETIC required output boundary"}]
        if extra_requirement:
            self.task["requirements"].append({"id": "detail", "question": "解释是否可查阅？", "expected": "必要解释可按需查阅", "critical": False, "basis": "supplied_material"})
        self.task_path = self.root / "task.json"
        self.task_path.write_bytes(g.encoded(self.task))
        self.run = self.root / "run"
        self.page = self.root / "page.txt"
        self.page.write_text("SYNTHETIC page evidence, not a rendered screenshot")
        self.benchmark = self.root / "approved-reference.md"
        self.benchmark.write_text("当前暂不发布。回滚演练尚未完成。日期待定。", encoding="utf-8")
        args = argparse.Namespace(task=self.task_path, artifact=self.candidate, run_dir=self.run,
                                  source=[self.source], original=[], presentation=[self.page] if presentation == "available" else [],
                                  benchmark=[self.benchmark] if full_mark else [])
        g.prepare(args)
        self.manifest = g.load(self.run / "manifest.json")
        self.text = (self.run / "artifact.txt").read_text("utf-8")
        self.quote = {"kind": "quote", "start": 0, "end": 7, "quote": self.text[:7]}

    def head(self, role):
        return {"schema_version": g.SCHEMA_VERSION, "role": role, "packet_sha256": g.packet(self.run, role)[1],
                "artifact_sha256": self.manifest["artifact_sha256"],
                "context_id": "synthetic-reader-context" if role.startswith("reader") else "synthetic-professional-context"}

    def dimensions(self):
        return [{"id": name, "status": "scored", "score": 95, "rationale": "SYNTHETIC representative evidence", "evidence": [copy.deepcopy(self.quote)]}
                if name != "presentation" else {"id": name, "status": "not_applicable", "score": None, "rationale": "Text-only task", "evidence": []}
                for name in sorted(g.DIMENSIONS)]

    def save(self, name, value):
        path = self.root / name
        path.write_bytes(g.encoded(value))
        return path

    def assessment(self, status):
        return {"status": status, "rationale": "SYNTHETIC supported observation", "evidence": [copy.deepcopy(self.quote)]}

    def incomplete(self, value, validity="valid", disclosure="clear"):
        value["ratings"].update(validity=self.assessment(validity),
                                completion_quality=self.assessment("not_applicable"),
                                failure_disclosure=self.assessment(disclosure))

    def completion(self):
        """Synthetic full records test controls, not a real dictionary or expert review."""
        plan = g.load(self.run / "metric-plan.json")
        tokens = [{"start": m.start(), "end": m.end(), "quote": m[0]} for m in re.finditer(r"[A-Za-z]+|[\u3400-\u9fff]+", self.text)]
        chinese = [t for t in tokens if re.search(r"[\u3400-\u9fff]", t["quote"])]
        inputs = {key: [] for key in g.metric_contract.INVENTORIES}
        inputs.update(wordlists={"zh_char": {"version": "SYNTHETIC", "entries": list(set(g.metrics.HAN.findall(self.text)))},
                                 "en_word": {"version": "SYNTHETIC", "entries": list(set(g.metrics.WORD.findall(self.text))) }},
            tokenization={"method": "SYNTHETIC predefined tokens, not a linguistic benchmark", "version": "1", "tokens": chinese,
                          "wordlist": {"version": "SYNTHETIC", "entries": [t["quote"] for t in chinese] or ["合成"]}},
            pos_tokens={"method": "SYNTHETIC predefined tags", "version": "1", "tokens": [{**t, "tag": "synthetic"} for t in tokens],
                        "categories": {"function": [], "preposition": []}})
        if self.task["profile"] in {"functional", "message"}:
            inputs["opening"] = {"end": len(self.text), "basis": "SYNTHETIC complete test range, not a first screen",
                "answers": [{"id": r["id"], "span": {k: self.quote[k] for k in ("start", "end", "quote")} if self.text else None}
                            for r in self.task["requirements"] if r["critical"]]}
        if self.task["presentation"] == "available" and self.text:
            inputs["geometry"] = [{"state": "default", "text_sha256": self.manifest["artifact_sha256"],
                "capture_method": "SYNTHETIC one-line control fixture, not a rendered-page claim", "presentation_index": 0,
                "viewport_height": 900, "content_height": 900, "unmeasured_content": [], "lines": [{"id": "L1",
                    "span": {"start": 0, "end": len(self.text), "quote": self.text}, "y": 0, "height": 24, "font_size": 16,
                    "line_height": 24, "paragraph_gap": 12, "block_id": "P1"}]}]
        annotations = {}
        for spec in plan["metrics"]:
            if spec["mode"] != "semantic" or spec["excluded_reason"]:
                continue
            status = spec.get("categories", ["pass"])[0]
            annotations[spec["id"]] = {"groups": [{"unit_ids": spec["unit_ids"], "status": status,
                "reason": "SYNTHETIC reviewed control units"}] if spec["unit_ids"] else []}
        block_ids = plan["inventory_unit_ids"]
        return {"inputs": inputs, "annotations": annotations, "dispositions": {},
                "inventory_audits": {key: {"groups": [{"unit_ids": block_ids, "reason": "SYNTHETIC empty inventory audited", "entry_ids": []}]
                    if block_ids else []} for key in g.metric_contract.INVENTORIES}}

    def reviews(self, packet_mode="delta", reader_answers=None):
        free = {**self.head("reader-free"), "summary": "暂不发布，回滚演练未完成，日期待定", "experience": {"entry": "看到当前判断", "body": "解释可接续", "use": "知道前提未满足"}}
        free_path = self.save("free.json", free)
        g.questions(argparse.Namespace(run=self.run, free_result=free_path))
        priority = g.load(self.run / "metrics.json")["review_signal_ids"]
        professional = {**self.head("professional"), "dimensions": self.dimensions(), "findings": [],
                        "strengths": [{"description": "SYNTHETIC clear conditions", "evidence": [self.quote]}], "limits": [],
                        "measurement_completion": self.completion(),
                        "metric_review": {"groups": [{"signal_ids": priority, "decision": "retain", "reason": "SYNTHETIC no confirmed problem"}] if priority else []}}
        reader = {**self.head("reader-tasks"), "free_response_sha256": g.digest(free_path.read_bytes()),
                  "answers": [{"id": item["id"], "answer": (reader_answers or {}).get(item["id"], item["expected"]), "evidence": [self.quote]} for item in self.task["requirements"]]}
        result = g.verdict_packet(argparse.Namespace(run=self.run, professional=self.save("professional.json", professional), reader=self.save("reader.json", reader), packet_mode=packet_mode))
        if result["status"] == "measurement-repair-required":
            repair_path = self.run / "packets/measurement-repair.json"
            repair = g.load(repair_path)
            professional["measurement_repair"] = {"packet_sha256": g.digest(repair_path.read_bytes()), "base_sha256": repair["base_sha256"],
                "results": [{"id": r["id"], "status": "still_pending", "reason": "SYNTHETIC deliberately unresolved to exercise partial-result delivery"} for r in repair["candidates"]], "withdrawals": []}
            g.verdict_packet(argparse.Namespace(run=self.run, professional=self.save("professional.json", professional), reader=self.save("reader.json", reader), packet_mode=packet_mode))
        verdict = {**self.head("verdict"), "dimensions": self.dimensions(), "findings": [],
                   "strengths": professional["strengths"], "limits": [], "withdrawals": [],
                   "tasks": [{"id": a["id"], "status": "met", "reader_answer_quote": a["answer"], "rationale": "SYNTHETIC supported match", "evidence": [self.quote]} for a in reader["answers"]],
                   "paths": {key: {"status": "clear", "rationale": "SYNTHETIC clear path", "evidence": [self.quote]} for key in ("entry", "body", "use")},
                   "constraints": [{"id": c["id"], "status": "met", "rationale": "SYNTHETIC constraint met", "evidence": [self.quote]} for c in self.task["constraints"]],
                   "overall_score": 95, "overall_reason": "SYNTHETIC reader tasks completed without confirmed barriers",
                   "reader_limits": [], "ratings": {"validity": self.assessment("valid"),
                       "completion_quality": self.assessment("full"), "failure_disclosure": self.assessment("not_applicable")}}
        return professional, reader, verdict


class GraderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.f = Fixture(self.tmp.name)

    def check(self, value):
        return g.calculate(self.f.run, self.f.manifest, value)

    def test_complete_grade_and_real_cli_verify(self):
        _, _, verdict = self.f.reviews()
        path = self.f.save("verdict.json", verdict)
        result = g.finalize(argparse.Namespace(run=self.f.run, verdict=path))
        self.assertEqual(result["overall_score"], 95)
        self.assertEqual(result["status"], "complete")
        command = [sys.executable, "-B", str(ROOT / "scripts/grader.py"), "verify", "--run", str(self.f.run)]
        checked = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertEqual(json.loads(checked.stdout)["status"], "verified")
        grade = g.load(self.f.run / "grade.json")
        self.assertEqual(grade["percentage_score"], 95)
        self.assertNotIn("total", grade)

    def test_blind_packet_excludes_private_answers_sources_and_author_goal(self):
        p, _ = g.packet(self.f.run, "reader-free")
        for key in ("requirements", "expected", "assets", "constraints", "author_context_ids"):
            self.assertNotIn(key, p)
        self.assertEqual(p["goal"], self.f.task["reader_goal"])
        self.assertNotEqual(p["goal"], self.f.task["goal"])

    def test_evidence_protocol_is_in_every_packet_that_requests_evidence(self):
        initial, _ = g.packet(self.f.run, "professional")
        self.assertEqual(initial["evidence_contract"]["quote"]["kind"], "quote")
        self.f.reviews()
        for name in ("reader-tasks", "verdict"):
            current, _ = g.packet(self.f.run, name)
            self.assertEqual(current["evidence_contract"], g.EVIDENCE_CONTRACT)

    def test_questions_not_available_before_free_response(self):
        self.assertFalse((self.f.run / "packets/reader-tasks.json").exists())
        self.f.reviews()
        p, _ = g.packet(self.f.run, "reader-tasks")
        self.assertEqual({q["id"] for q in p["questions"]}, {"decision", "date"})
        self.assertTrue(all(set(q) == {"id", "question"} for q in p["questions"]))
        self.assertTrue(all(r["expected"] not in json.dumps(p, ensure_ascii=False) for r in self.f.task["requirements"]))

    def test_rich_content_and_full_dimension_marks_cannot_hide_body_barrier(self):
        _, _, v = self.f.reviews()
        v["paths"]["body"]["status"] = "material_barrier"
        with self.assertRaisesRegex(g.Blocked, "table result"):
            self.check(v)
        v["overall_score"] = 70
        grade = self.check(v)
        self.assertEqual(grade["score_ceiling"], 70)
        self.assertTrue(all(d["score"] == 95 for d in grade["dimensions"] if d["status"] == "scored"))

    def test_good_opening_does_not_waive_blocked_body(self):
        _, _, v = self.f.reviews()
        v["paths"]["body"]["status"] = "blocked"
        self.f.incomplete(v)
        with self.assertRaises(g.Blocked):
            self.check(v)
        v["overall_score"] = 55
        self.assertEqual(self.check(v)["tier"], "解决了一部分，关键问题仍未解决")

    def test_shortness_does_not_compensate_for_missing_critical_answer(self):
        _, _, v = self.f.reviews()
        v["tasks"][0]["status"] = "failed"
        self.f.incomplete(v)
        with self.assertRaises(g.Blocked):
            self.check(v)
        v["overall_score"] = 55
        self.assertEqual(self.check(v)["score_ceiling"], 55)

    def test_no_critical_task_met_is_not_automatically_zero(self):
        _, _, v = self.f.reviews()
        for item in v["tasks"]:
            item["status"] = "failed"
        self.f.incomplete(v)
        v["overall_score"] = 30
        self.assertEqual(self.check(v)["overall_score"], 30)

    def test_low_score_is_complete_evaluation_not_a_failed_delivery(self):
        _, _, v = self.f.reviews()
        v["tasks"][0]["status"] = "failed"
        self.f.incomplete(v)
        v["overall_score"] = 55
        result = g.finalize(argparse.Namespace(run=self.f.run, verdict=self.f.save("verdict.json", v)))
        self.assertEqual(result["status"], "complete")
        self.assertTrue((self.f.run / "report.md").exists())

    def test_missing_applicable_scope_yields_partial_without_fake_score(self):
        _, _, v = self.f.reviews()
        v["paths"]["body"] = {"status": "unassessed", "rationale": "not read", "evidence": []}
        with self.assertRaises(g.Blocked):
            self.check(v)
        v["overall_score"] = None
        self.assertEqual(self.check(v)["evaluation_status"], "partial")

    def test_prose_literary_task_does_not_require_action_or_one_moral(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp, profile="literary")
            _, _, v = f.reviews()
            v["paths"]["use"] = {"status": "not_applicable", "rationale": "No executable action required", "evidence": []}
            self.assertEqual(g.calculate(f.run, f.manifest, v)["overall_score"], 95)

    def test_functional_task_cannot_skip_actual_use_or_body(self):
        _, _, v = self.f.reviews()
        for key in ("body", "use"):
            invalid = copy.deepcopy(v)
            invalid["paths"][key]["status"] = "not_applicable"
            with self.assertRaises(g.Blocked):
                self.check(invalid)

    def test_absence_is_not_positive_evidence_for_a_met_reader_task(self):
        _, _, v = self.f.reviews()
        v["tasks"][0]["evidence"] = [{"kind": "absence", "requirement_id": "decision", "scope": "all", "reason": "SYNTHETIC missing relation"}]
        with self.assertRaisesRegex(g.Blocked, "absence alone"):
            self.check(v)

    def test_absence_or_external_quote_cannot_award_full_dimension_marks(self):
        _, _, v = self.f.reviews()
        v["dimensions"][0]["evidence"] = [{"kind": "absence", "requirement_id": "decision", "scope": "all", "reason": "SYNTHETIC missing relation"}]
        with self.assertRaises(g.Blocked):
            self.check(v)

    def test_reader_answer_cannot_be_rewritten_by_judge(self):
        _, _, v = self.f.reviews()
        v["tasks"][0]["reader_answer_quote"] = "Invented correct answer"
        with self.assertRaisesRegex(g.Blocked, "raw reader answer"):
            self.check(v)

    def test_author_same_reviewer_and_changed_reader_context_are_rejected(self):
        _, _, v = self.f.reviews()
        for identity in ("synthetic-author-context", "synthetic-reader-context", "different-professional-context"):
            invalid = copy.deepcopy(v)
            invalid["context_id"] = identity
            with self.assertRaises(g.Blocked):
                self.check(invalid)

    def test_wrong_hash_role_schema_or_boolean_score_rejected(self):
        _, _, v = self.f.reviews()
        for change in ({"packet_sha256": "0" * 64}, {"artifact_sha256": "0" * 64}, {"role": "reader-free"},
                       {"schema_version": True}, {"overall_score": True}, {"overall_score": 100}):
            with self.subTest(change=change), self.assertRaises(g.Blocked):
                self.check({**v, **change})

    def test_missing_reviews_block_finalization(self):
        with self.assertRaises((g.Blocked, OSError)):
            g.finalize(argparse.Namespace(run=self.f.run, verdict=self.f.save("verdict.json", {})))

    def test_stale_original_and_snapshot_are_rejected(self):
        self.f.reviews()
        original = self.f.candidate.read_bytes()
        self.f.candidate.write_bytes(original + b" changed")
        with self.assertRaisesRegex(g.Blocked, "Original input changed"):
            g.read_run(self.f.run)
        self.f.candidate.write_bytes(original)
        (self.f.run / "artifact.txt").write_text("changed")
        with self.assertRaises(g.Blocked):
            g.read_run(self.f.run)

    def test_source_and_rule_versions_cannot_silently_change(self):
        self.f.source.write_text("changed source")
        with self.assertRaises(g.Blocked):
            g.read_run(self.f.run)
        with patch.object(g, "implementation", return_value="changed"):
            with self.assertRaises(g.Blocked):
                g.read_run(self.f.run)

    def test_same_run_cannot_be_reset(self):
        args = argparse.Namespace(task=self.f.task_path, artifact=self.f.candidate, run_dir=self.f.run, source=[], original=[], presentation=[])
        with self.assertRaises(g.Blocked):
            g.prepare(args)

    def test_quotes_use_unicode_positions_and_not_just_substring_presence(self):
        _, _, v = self.f.reviews()
        v["tasks"][0]["evidence"][0] = {"kind": "quote", "start": 1, "end": 8, "quote": self.f.text[:7]}
        with self.assertRaisesRegex(g.Blocked, "Quote does not match"):
            self.check(v)

    def test_duplicate_root_cause_is_not_counted_twice(self):
        _, _, v = self.f.reviews()
        finding = {"id": "F1", "reading_effect": "none", "root_cause": "same", "dimension": "value", "severity": "minor", "impact": "SYNTHETIC minor cost", "recommendation": "SYNTHETIC fix", "evidence": [self.f.quote]}
        v["findings"] = [finding, {**finding, "id": "F2"}]
        next(d for d in v["dimensions"] if d["id"] == "value")["score"] = 85
        with self.assertRaisesRegex(g.Blocked, "counted more than once"):
            self.check(v)

    def test_confirmed_issue_limits_dimension_and_overall(self):
        _, _, v = self.f.reviews()
        for severity, ceiling in g.SEVERITIES.items():
            invalid = copy.deepcopy(v)
            invalid["findings"] = [{"id": "F1", "reading_effect": "none", "root_cause": "SYNTHETIC", "dimension": "value", "severity": severity, "impact": "SYNTHETIC impact", "recommendation": "SYNTHETIC fix", "evidence": [self.f.quote]}]
            with self.assertRaises(g.Blocked):
                self.check(invalid)
            next(d for d in invalid["dimensions"] if d["id"] == "value")["score"] = 50 if severity == "critical" else ceiling
            if severity == "critical":
                self.f.incomplete(invalid, validity="partly_invalid")
            invalid["overall_score"] = ceiling
            self.assertEqual(self.check(invalid)["score_ceiling"], ceiling)

    def test_sealed_free_response_cannot_be_replaced(self):
        self.f.reviews()
        with self.assertRaises(g.Blocked):
            g.seal(self.f.run, "reviews/reader-free.json", b"changed")

    def test_report_edit_is_not_verified(self):
        _, _, v = self.f.reviews()
        g.finalize(argparse.Namespace(run=self.f.run, verdict=self.f.save("verdict.json", v)))
        (self.f.run / "report.md").write_text("100/100")
        with self.assertRaises(g.Blocked):
            g.verify(argparse.Namespace(run=self.f.run))

    def test_root_name_is_not_a_runtime_requirement(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy_root = Path(tmp) / "arbitrary-folder-name"
            shutil.copytree(ROOT, copy_root, ignore=shutil.ignore_patterns("__pycache__"))
            self.assertEqual(g.implementation(), self._copied_fingerprint(copy_root))

    def _copied_fingerprint(self, root):
        value = subprocess.run([sys.executable, "-B", "-c", "import sys;sys.path.insert(0,sys.argv[1]);import grader;print(grader.implementation())", str(root / "scripts")], capture_output=True, text=True)
        self.assertEqual(value.returncode, 0, value.stderr)
        return value.stdout.strip()

    def test_duplicate_json_keys_and_nonfinite_numbers_are_rejected(self):
        for raw in ('{"a":1,"a":2}', '{"a":NaN}', '{"a":Infinity}'):
            with self.assertRaises(g.Blocked):
                g.parse(raw)

    def test_html_is_text_extraction_not_render_verification(self):
        result = g.extract(Path("x.html"), b"<html><head><title>hidden</title></head><script>bad()</script><p>Visible</p></html>")
        self.assertIn("Visible", result)
        self.assertNotIn("bad()", result)
        self.assertNotIn("hidden", result)
        with self.assertRaises(g.Blocked):
            g.extract(Path("x.pdf"), b"%PDF")

    def test_out_of_run_record_path_and_fake_available_page_are_rejected(self):
        with self.assertRaises(g.Blocked):
            g.inside(self.f.run, "../source.txt")
        task = copy.deepcopy(self.f.task)
        task["presentation"] = "available"
        self.f.task_path.write_bytes(g.encoded(task))
        with self.assertRaises(g.Blocked):
            g.prepare(argparse.Namespace(task=self.f.task_path, artifact=self.f.candidate, run_dir=Path(self.tmp.name) / "new-run", source=[], original=[], presentation=[]))

    def test_unavailable_page_is_unassessed_not_zero_or_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp, presentation="unavailable")
            dims = f.dimensions()
            page = next(d for d in dims if d["id"] == "presentation")
            with self.assertRaises(g.Blocked):
                g.dimensions(f.run, f.manifest, dims)
            page.update(status="unassessed", score=None, rationale="Actual page not acquired")
            g.dimensions(f.run, f.manifest, dims)

    def test_available_page_requires_bound_presentation_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp, presentation="available")
            dims = f.dimensions()
            page = next(d for d in dims if d["id"] == "presentation")
            page.update(status="scored", score=95, evidence=[f.quote])
            with self.assertRaises(g.Blocked):
                g.dimensions(f.run, f.manifest, dims)
            ref = next(x for x in f.manifest["files"] if x["role"] == "presentation")["snapshot"]
            page["evidence"] = [{"kind": "presentation", "file": ref, "observation": "SYNTHETIC observation, not actual rendering"}]
            g.dimensions(f.run, f.manifest, dims)

    def test_unknown_requirement_or_duplicate_dimension_is_rejected(self):
        _, _, v = self.f.reviews()
        invalid = copy.deepcopy(v)
        invalid["tasks"][0]["id"] = "invented-task"
        with self.assertRaises(g.Blocked):
            self.check(invalid)
        invalid = copy.deepcopy(v)
        invalid["dimensions"][0] = copy.deepcopy(invalid["dimensions"][1])
        with self.assertRaises(g.Blocked):
            self.check(invalid)

    def test_wrong_reader_context_and_same_role_context_are_rejected(self):
        _, r, _ = self.f.reviews()
        r["context_id"] = "new-reader-that-has-seen-answers"
        with self.assertRaisesRegex(g.Blocked, "first-read context"):
            g.reader(self.f.run, self.f.manifest, r)
        p = g.load(self.f.run / "reviews/professional.json")
        p["context_id"] = r["context_id"] = "synthetic-reader-context"
        with self.assertRaisesRegex(g.Blocked, "must be distinct"):
            g.verdict_packet(argparse.Namespace(run=self.f.run, professional=self.f.save("new-p.json", p), reader=self.f.save("new-r.json", r)))

    def test_changed_input_rubric_and_result_are_not_reused(self):
        _, _, v = self.f.reviews()
        g.finalize(argparse.Namespace(run=self.f.run, verdict=self.f.save("v.json", v)))
        grade = g.load(self.f.run / "grade.json")
        grade["overall_score"] = 100
        (self.f.run / "grade.json").write_bytes(g.encoded(grade))
        with self.assertRaises(g.Blocked):
            g.verify(argparse.Namespace(run=self.f.run))

    def test_incomplete_does_not_claim_fully_scored(self):
        _, _, v = self.f.reviews()
        v["tasks"][0]["status"] = "unassessed"
        v["overall_score"] = None
        grade = self.check(v)
        self.assertEqual(grade["evaluation_status"], "partial")
        self.assertIsNone(grade["score_ceiling"])
        self.assertIn("整体分待评", g.report(grade).decode())

    def test_original_finding_cannot_disappear_without_supported_withdrawal(self):
        _, _, v = self.f.reviews()
        issue = {"id": "F1", "reading_effect": "none", "root_cause": "SYNTHETIC overlooked condition", "dimension": "value", "severity": "minor", "impact": "SYNTHETIC", "recommendation": "SYNTHETIC", "evidence": [self.f.quote]}
        previous = g.load(self.f.run / "reviews/professional.json")
        previous["findings"] = [issue]
        # Exercise the decision validator without replacing a sealed record.
        actual_load = g.load
        def initial(path):
            return previous if Path(path) == self.f.run / "reviews/professional.json" else actual_load(path)
        with patch.object(g, "load", side_effect=initial):
            with self.assertRaisesRegex(g.Blocked, "disappeared"):
                self.check(v)
            v["withdrawals"] = [{"finding_id": "F1", "reason": "SYNTHETIC supported correction", "evidence": [self.f.quote]}]
            self.assertEqual(self.check(v)["overall_score"], 95)

    def test_all_profiles_have_supported_dimensions(self):
        profiles = g.load(ROOT / "config/profiles.json")
        self.assertTrue(profiles["percentage_enabled"])
        self.assertEqual(set(profiles["profiles"]), {"functional", "literary", "creative", "message"})
        for value in profiles["profiles"].values():
            self.assertEqual(set(value["dimensions"]), g.DIMENSIONS)

    def test_boolean_dimension_score_is_not_integer_grade(self):
        _, _, v = self.f.reviews()
        v["dimensions"][0]["score"] = True
        with self.assertRaises(g.Blocked):
            self.check(v)

    def test_sensitive_html_text_cannot_execute_in_markdown_report(self):
        self.assertEqual(g.safe("<script>alert(1)</script>"), "&lt;script&gt;alert(1)&lt;/script&gt;")

    def test_unknown_stage_and_no_critical_task_are_rejected(self):
        task = copy.deepcopy(self.f.task)
        task["stage"] = "pretend-final"
        with self.assertRaises(g.Blocked):
            g.validate_task(task)
        task["stage"] = "final"
        for req in task["requirements"]:
            req["critical"] = False
        with self.assertRaises(g.Blocked):
            g.validate_task(task)


if __name__ == "__main__":
    unittest.main()
