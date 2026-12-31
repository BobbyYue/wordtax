"""Lossless transport, unchanged validation, and reusable native extraction."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_grader import Fixture, g

spec = importlib.util.spec_from_file_location("lark_ingest", g.ROOT / "scripts/lark_ingest.py")
ingest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ingest)


class DeltaTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.f = Fixture(self.temp.name)
        self.professional, self.reader, self.full = self.f.reviews()
        self.packet = g.packet(self.f.run, "verdict")[0]

    def delta(self, value=None):
        value = copy.deepcopy(value or self.full)
        fields = {}
        old = self.professional
        for key in ("dimensions", "findings", "strengths", "limits"):
            current = value.pop(key)
            if key == "dimensions":
                fields[key] = [d for d in current if d not in old[key]]
            elif key == "findings":
                fields["upsert_findings"] = [f for f in current if f not in old[key]]
                fields["remove_findings"] = [f["id"] for f in old[key] if f["id"] not in {x["id"] for x in current}]
            elif current != old[key]:
                fields[key] = current
        value["professional_delta"] = {"base_sha256": g.digest((self.f.run / "reviews/professional.json").read_bytes()), **fields}
        return g.review_delta.evidence_view(value, self.packet["evidence_registry"])

    def test_unchanged_result_and_all_output_bytes_equal(self):
        direct = g.calculate(self.f.run, self.f.manifest, self.full)
        compact = g.calculate(self.f.run, self.f.manifest, self.delta())
        self.assertEqual(direct, compact)
        self.assertEqual(g.report(direct), g.report(compact))
        self.assertEqual(g.detail_files(direct), g.detail_files(compact))

    def test_new_finding_and_changed_dimension_are_not_dropped(self):
        full = copy.deepcopy(self.full)
        issue = {"id": "F1", "reading_effect": "none", "root_cause": "Synthetic local ambiguity", "dimension": "expression", "severity": "minor",
                 "impact": "Synthetic reader must reread", "recommendation": "Clarify the reference", "evidence": [self.f.quote]}
        full["findings"] = [issue]
        next(d for d in full["dimensions"] if d["id"] == "expression")["score"] = 85
        full["overall_score"] = 85
        a = g.calculate(self.f.run, self.f.manifest, full)
        b = g.calculate(self.f.run, self.f.manifest, self.delta(full))
        self.assertEqual(a, b)
        self.assertEqual(b["findings"], [issue])

    def test_pending_score_stays_pending_in_delta(self):
        full = copy.deepcopy(self.full)
        full["paths"]["body"] = {"status": "unassessed", "rationale": "Synthetic unread part", "evidence": []}
        full["overall_score"] = None
        self.assertEqual(g.calculate(self.f.run, self.f.manifest, full), g.calculate(self.f.run, self.f.manifest, self.delta(full)))

    def test_all_profiles_preserve_the_same_judgments(self):
        for profile in ("functional", "literary", "creative", "message"):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory() as tmp:
                f = Fixture(tmp, profile=profile)
                _, _, full = f.reviews()
                delta = {k: copy.deepcopy(v) for k, v in full.items() if k not in {"dimensions", "findings", "strengths", "limits"}}
                delta["professional_delta"] = {"base_sha256": g.digest((f.run / "reviews/professional.json").read_bytes())}
                self.assertEqual(g.calculate(f.run, f.manifest, full), g.calculate(f.run, f.manifest, delta))

    def test_approved_full_marks_keep_benchmark_evidence_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp, full_mark=True)
            _, _, full = f.reviews()
            file = next(x["snapshot"] for x in f.manifest["files"] if x["role"] == "benchmark")
            quote = (f.run / file).read_text()
            full["full_mark_checks"] = [{"id": "condition", "status": "met", "rationale": "Synthetic approved comparison",
                "evidence": [f.quote, {"kind": "quote", "file": file, "start": 0, "end": len(quote), "quote": quote}]}]
            full["overall_score"] = 100
            delta = {k: copy.deepcopy(v) for k, v in full.items() if k not in {"dimensions", "findings", "strengths", "limits"}}
            delta["professional_delta"] = {"base_sha256": g.digest((f.run / "reviews/professional.json").read_bytes())}
            self.assertEqual(g.calculate(f.run, f.manifest, full), g.calculate(f.run, f.manifest, delta))
            self.assertEqual(g.calculate(f.run, f.manifest, delta)["overall_score"], 100)
            delta["full_mark_checks"][0]["evidence"] = [f.quote]
            with self.assertRaisesRegex(g.Blocked, "bound reference"):
                g.calculate(f.run, f.manifest, delta)

    def test_unknown_mixed_or_forged_evidence_reference_is_blocked(self):
        for item in ({"ref": "E9999"}, {"ref": next(iter(self.packet["evidence_registry"])), "quote": "altered"}, {"ref": None}):
            value = self.delta()
            value["tasks"][0]["evidence"] = [item]
            with self.assertRaisesRegex(g.Blocked, "evidence reference"):
                g.calculate(self.f.run, self.f.manifest, value)

    def test_new_unregistered_exact_quote_still_works(self):
        value = self.delta()
        a = self.f.text.index("日期待定")
        value["tasks"][1]["evidence"] = [{"kind": "quote", "start": a, "end": a + 4, "quote": "日期待定"}]
        self.assertEqual(g.calculate(self.f.run, self.f.manifest, value)["overall_score"], 95)

    def test_wrong_delta_base_unknown_field_and_mixed_complete_fields_blocked(self):
        for change in ("base", "unknown", "mixed", "null", "dimension", "duplicate", "remove"):
            value = self.delta()
            d = value["professional_delta"]
            if change == "base": d["base_sha256"] = "old"
            elif change == "unknown": d["skip_checks"] = True
            elif change == "mixed": value["dimensions"] = self.f.dimensions()
            elif change == "null": value["professional_delta"] = None
            elif change == "dimension": d["dimensions"] = [{"id": "sixth"}]
            elif change == "duplicate": d["dimensions"] = [self.f.dimensions()[0]] * 2
            else: d["remove_findings"] = ["not-known"]
            with self.subTest(change=change), self.assertRaises(g.Blocked):
                g.calculate(self.f.run, self.f.manifest, value)

    def test_earlier_finding_removal_still_needs_withdrawal(self):
        issue = {"id": "F1", "reading_effect": "none", "root_cause": "Synthetic prior finding", "dimension": "value", "severity": "minor",
                 "impact": "Synthetic", "recommendation": "Synthetic", "evidence": [self.f.quote]}
        previous = copy.deepcopy(self.professional)
        previous["findings"] = [issue]
        actual = g.load
        def load(path):
            return previous if Path(path) == self.f.run / "reviews/professional.json" else actual(path)
        value = self.delta()
        value["professional_delta"]["remove_findings"] = ["F1"]
        with patch.object(g, "load", side_effect=load):
            with self.assertRaisesRegex(g.Blocked, "disappeared"):
                g.calculate(self.f.run, self.f.manifest, value)
            value["withdrawals"] = [{"finding_id": "F1", "reason": "Synthetic evidenced correction", "evidence": [self.f.quote]}]
            self.assertEqual(g.calculate(self.f.run, self.f.manifest, value)["overall_score"], 95)

    def test_wrong_reviewer_and_missing_fresh_task_checks_still_blocked(self):
        value = self.delta()
        value["context_id"] = "another-professional-context"
        with self.assertRaises(g.Blocked): g.calculate(self.f.run, self.f.manifest, value)
        for key in ("tasks", "paths", "ratings", "constraints", "reader_limits", "withdrawals"):
            value = self.delta()
            value.pop(key)
            with self.subTest(key=key), self.assertRaises(g.Blocked):
                g.calculate(self.f.run, self.f.manifest, value)

    def test_delta_packet_keeps_raw_reader_words_and_recoverable_sources(self):
        p = self.packet
        self.assertNotIn("artifact_text", p)
        self.assertNotIn("independent_professional", p)
        self.assertNotIn("assets", p)
        self.assertEqual(g.review_delta.expand_evidence(p["reader_tasks"], p["evidence_registry"]), self.reader)
        self.assertEqual(p["prior_context"]["required_context_id"], self.professional["context_id"])
        for item in [p["prior_context"]["professional_packet"], p["prior_context"]["professional_result"], p["prior_context"]["artifact"], *p["prior_context"]["assets"]]:
            self.assertEqual(g.digest((self.f.run / item["file"]).read_bytes()), item["sha256"])
            self.assertNotIn("text", item)

    def test_reader_packets_do_not_gain_expert_answers_or_reference_registry(self):
        for role in ("reader-free", "reader-tasks"):
            p = g.packet(self.f.run, role)[0]
            for key in ("evidence_registry", "professional_delta", "prior_context", "expected", "quantitative_measurement"):
                self.assertNotIn(key, p)

    def test_full_packet_and_complete_response_still_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            _, _, v = f.reviews(packet_mode="full")
            p = g.packet(f.run, "verdict")[0]
            self.assertEqual(p["artifact_text"], f.text)
            self.assertIn("independent_professional", p)
            self.assertEqual(g.calculate(f.run, f.manifest, v)["overall_score"], 95)

    def test_finished_delta_is_resolved_preserved_and_verified(self):
        file = self.f.save("delta.json", self.delta())
        result = g.finish(argparse.Namespace(run=self.f.run, verdict=file))
        self.assertEqual(result["verification"], "verified")
        raw = g.load(self.f.run / "reviews/verdict.json")
        expanded = g.load(self.f.run / "reviews/verdict-resolved.json")
        self.assertIn("professional_delta", raw)
        self.assertNotIn("professional_delta", expanded)
        self.assertEqual(expanded, self.full)
        self.assertEqual(g.verify(argparse.Namespace(run=self.f.run))["overall_score"], 95)

    def test_finish_does_not_report_verified_when_second_check_fails(self):
        with patch.object(g, "verify", side_effect=g.Blocked("synthetic final check")):
            with self.assertRaisesRegex(g.Blocked, "final check"):
                g.finish(argparse.Namespace(run=self.f.run, verdict=self.f.save("delta.json", self.delta())))

    def test_tampered_resolved_output_is_rejected(self):
        g.finish(argparse.Namespace(run=self.f.run, verdict=self.f.save("delta.json", self.delta())))
        (self.f.run / "reviews/verdict-resolved.json").write_text("{}")
        with self.assertRaisesRegex(g.Blocked, "Sealed"):
            g.verify(argparse.Namespace(run=self.f.run))

    def test_batch_locator_equals_single_queries_including_duplicates_and_unicode(self):
        quotes = ["日期待定", "当前", "不存在", "日期待定"]
        file = self.f.save("quotes.json", quotes)
        batch = g.locate(argparse.Namespace(run=self.f.run, quotes_json=file))
        for quote, found in zip(quotes, batch):
            self.assertEqual(found, {"quote": quote, "matches": g.locate(argparse.Namespace(run=self.f.run, quote=quote))})
        for bad in ([], [""], [1], {"quote": "当前"}):
            with self.subTest(bad=bad), self.assertRaises(g.Blocked):
                g.locate(argparse.Namespace(run=self.f.run, quotes_json=self.f.save("bad.json", bad)))


class LarkIngestTests(unittest.TestCase):
    def extract(self, content):
        return ingest.convert(content)

    def test_inline_text_numbers_conditions_links_and_order_preserved(self):
        text, _, _ = self.extract('<title id="t">说明</title><p id="p">尚未<b>通过</b>，只在<a href="https://example.test">条件</a>齐备时再评审；12%保持不变。</p>')
        self.assertIn("尚未**通过**", text)
        self.assertIn("[条件](https://example.test)齐备", text)
        self.assertIn("12%保持不变", text)

    def test_nested_lists_keep_sequence_and_ordered_numbers(self):
        text, _, _ = self.extract('<ol><li id="a">第一<p>解释</p><b>后补</b></li><li>第二</li></ol>')
        self.assertLess(text.index("第一"), text.index("解释"))
        self.assertLess(text.index("解释"), text.index("后补"))
        self.assertIn("1. 第一", text)
        self.assertIn("2. 第二", text)

    def test_native_resource_inventory_and_exact_exclusion_spans(self):
        text, options, info = self.extract('<p>正文<img src="image" name="example.png"/>后文</p><whiteboard token="w"/><sheet token="s"/>')
        self.assertEqual([x["type"] for x in info["resources"]], ["img", "whiteboard", "sheet"])
        for item in options["exclude_spans"]:
            self.assertEqual(text[item["start"]:item["end"]], item["quote"])
        measured = g.metrics.measure(text, g.load(g.ROOT / "config/metrics.json"), options)
        self.assertEqual(measured["visible_characters"], 4)

    def test_table_cells_and_merged_column_positions(self):
        text, _, info = self.extract('<table><thead><tr><th colspan="2">差异</th><th colspan="2">方向</th></tr></thead><tbody><tr><td>甲</td><td>乙</td><td>丙</td><td>丁</td></tr></tbody></table>')
        self.assertIn("| 差异 |  | 方向 |  |", text)
        self.assertIn("| 甲 | 乙 | 丙 | 丁 |", text)
        self.assertTrue(info["native_review_notes"])

    def test_rowspans_do_not_shift_following_cells(self):
        text, _, _ = self.extract('<table><tr><td rowspan="2">甲</td><td>乙</td></tr><tr><td>丙</td></tr></table>')
        self.assertIn("|  | 丙 |", text)

    def test_table_paragraphs_and_lists_are_not_silently_concatenated(self):
        text, options, _ = self.extract('<table><tr><td><p>先做</p><ol><li>一项</li><li>二项</li></ol><p>再做</p></td></tr></table>')
        self.assertIn("先做<br/>一项<br/>二项<br/>再做", text)
        self.assertEqual(len(options["exclude_spans"]), 3)

    def test_unknown_elements_retain_text_and_require_attention(self):
        text, _, info = self.extract('<callout><p>不能丢失的正文</p></callout>')
        self.assertIn("不能丢失的正文", text)
        self.assertTrue(any("callout" in note for note in info["native_review_notes"]))

    def test_entity_declarations_and_invalid_spans_are_rejected(self):
        for xml in ('<!DOCTYPE x [<!ENTITY a "boom">]><p>&a;</p>', '<table><tr><td colspan="0">x</td></tr></table>'):
            with self.assertRaises(ValueError): self.extract(xml)

    def test_import_freezes_original_revision_and_reuses_only_verified_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "fetch.json"
            raw = {"ok": True, "data": {"document": {"document_id": "synthetic", "revision_id": 7, "content": '<p id="p">当前未通过。</p>'}}}
            source.write_bytes(g.encoded(raw))
            args = argparse.Namespace(input=source, out_dir=root / "out")
            result = ingest.ingest(args)
            self.assertEqual(result["revision_id"], 7)
            self.assertEqual((args.out_dir / "source.json").read_bytes(), source.read_bytes())
            self.assertEqual(ingest.ingest(args)["status"], "reused")
            (args.out_dir / "candidate.md").write_text("改过")
            with self.assertRaisesRegex(ValueError, "Cached extraction changed"):
                ingest.ingest(args)

    def test_changed_original_and_unsuccessful_fetch_are_not_cached_as_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = root / "fetch.json"
            source.write_bytes(g.encoded({"ok": True, "data": {"document": {"content": "<p>原稿</p>"}}}))
            args = argparse.Namespace(input=source, out_dir=root / "out")
            ingest.ingest(args)
            source.write_bytes(g.encoded({"ok": False, "error": "synthetic auth denied"}))
            with self.assertRaisesRegex(ValueError, "changed"):
                ingest.ingest(args)
            args.out_dir = root / "new"
            with self.assertRaisesRegex(ValueError, "unsuccessful"):
                ingest.ingest(args)
            self.assertFalse(args.out_dir.exists())

    def test_unknown_existing_output_and_symlink_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = root / "fetch.json"
            source.write_bytes(g.encoded({"ok": True, "data": {"document": {"content": "<p>正文</p>"}}}))
            output = root / "out"; output.mkdir()
            with self.assertRaises(ValueError): ingest.ingest(argparse.Namespace(input=source, out_dir=output))
            alias = root / "alias"; alias.symlink_to(output, target_is_directory=True)
            with self.assertRaises(ValueError): ingest.ingest(argparse.Namespace(input=source, out_dir=alias))


if __name__ == "__main__":
    unittest.main()
