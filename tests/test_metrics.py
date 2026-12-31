"""Deterministic measurements and workflow controls; not human readability tests."""
import argparse
import copy
import csv
import hashlib
import io
import json
import tempfile
import unittest

from test_grader import Fixture, g

m, report = g.metrics, g.metric_report
CONFIG = g.load(g.ROOT / "config/metrics.json")


def measure(text, supplied=None, **kwargs):
    return m.measure(text, copy.deepcopy(CONFIG), supplied, **kwargs)


def row(details, key):
    return next(r for r in details["rows"] if r["id"] == key)


def at(text, quote):
    start = text.index(quote)
    return m.span(text, start, start + len(quote))


def retained(details):
    return {"groups": [{"signal_ids": details["review_signal_ids"], "decision": "retain",
                        "reason": "本例中有实际用途。"}]} if details["review_signal_ids"] else {"groups": []}


class MeasurementTests(unittest.TestCase):
    def test_unicode_original_offsets_and_quote_boundaries(self):
        text = '# 状态\n\n她说：“未必。”🙂\n\n下一段。'
        details = measure(text)
        signal = next(s for s in details["signals"] if s["kind"] == "defensive")
        self.assertEqual(signal["match"], at(text, "未必"))
        self.assertEqual(signal["context"]["quote"], '她说：“未必。”')
        self.assertEqual(signal["context"]["heading"], "状态")
        self.assertEqual(signal["line"], 3)
        self.assertEqual(details["text_sha256"], hashlib.sha256(text.encode()).hexdigest())

    def test_english_decimals_and_common_abbreviations(self):
        details = measure("Dr. Lin measured 3.14 seconds. It worked.")
        self.assertEqual(row(details, "sentence_en")["values"]["count"], 2)
        self.assertEqual(row(details, "sentence_zh")["state"], "not_applicable")

    def test_mixed_language_units_stay_separate(self):
        details = measure("ROI提高了。\n\nRevenue grew.")
        self.assertEqual(row(details, "sentence_zh")["values"]["count"], 1)
        self.assertEqual(row(details, "sentence_en")["values"]["count"], 1)
        self.assertEqual(row(details, "text")["values"]["english_words"], 3)

    def test_soft_wraps_lists_and_cells(self):
        details = measure("首行\n软换行\n\n- 项目甲\n- 项目乙\n\n| 列甲 | 列乙 |\n|---|---|\n| 值甲 | 值乙 |")
        self.assertEqual(row(details, "paragraph")["values"]["count"], 1)
        self.assertEqual(row(details, "list")["values"]["count"], 2)
        self.assertEqual(row(details, "cell")["values"]["count"], 4)

    def test_code_urls_markdown_excluded_identifiers_preserved(self):
        text = '# 标题\n\n**正文** conversion_type [链接](https://x.test/a)\n\n`未必`\n\n```py\n不代表\n```\n'
        masked = m.visible_mask(text)
        self.assertEqual(len(masked), len(text))
        self.assertEqual(masked.count("\n"), text.count("\n"))
        self.assertIn("conversion_type", masked)
        self.assertIn("链接", masked)
        self.assertNotIn("https", masked)
        self.assertNotIn("未必", masked)
        self.assertNotIn("不代表", masked)
        self.assertEqual(row(measure(text), "defensive")["values"]["occurrences"], 0)

    def test_registered_exclusion_is_bound_and_explained(self):
        text = "待评正文。未必。"
        supplied = {"exclude_spans": [{**at(text, "未必。"), "reason": "本例排除引文"}]}
        self.assertEqual(row(measure(text, supplied), "defensive")["values"]["occurrences"], 0)
        supplied["exclude_spans"][0]["quote"] = "别的版本"
        with self.assertRaises(ValueError):
            measure(text, supplied)

    def test_p90_uses_nearest_rank_and_empty_not_zero(self):
        self.assertEqual(m.distribution(list(range(1, 11)))["p90"], 9)
        self.assertIsNone(m.distribution([])["mean"])

    def test_repeat_counts_excess_copies_without_erasing_negation(self):
        details = measure("Ready. Ready. Not ready.")
        self.assertEqual(row(details, "repetition")["values"], {"sentences": 3, "repeated": 1, "ratio": 1 / 3})
        self.assertEqual(len([s for s in details["signals"] if s["kind"] == "repeat"]), 1)

    def test_overlapping_phrases_take_longest(self):
        config = copy.deepcopy(CONFIG)
        config["defensive_phrases"] = ["并不代表", "不代表", "并不代表"]
        result = m.measure("这并不代表通过。", config)
        self.assertEqual(row(result, "defensive")["values"]["occurrences"], 1)
        self.assertEqual(result["signals"][0]["match"]["quote"], "并不代表")

    def test_wordlist_absence_is_unmeasured_not_zero(self):
        details = measure("状态。")
        self.assertEqual(row(details, "zh_char")["state"], "unmeasured")
        self.assertIsNone(row(details, "zh_char")["values"])
        self.assertEqual(row(details, "en_word")["state"], "not_applicable")

    def test_wordlist_counts_tokens_unique_casefold_and_version(self):
        details = measure("Ready ready Novel NOVEL. 甲乙乙。", {"wordlists": {
            "zh_char": {"version": "synthetic-1", "entries": ["甲"]},
            "en_word": {"version": "synthetic-1", "entries": ["READY"]}}})
        self.assertEqual(row(details, "en_word")["values"]["outside"], 2)
        self.assertEqual(row(details, "en_word")["values"]["unique"], 1)
        self.assertEqual(row(details, "zh_char")["values"]["ratio"], 2 / 3)
        self.assertEqual(row(details, "zh_words")["state"], "unmeasured")

    def test_term_first_explanation_and_english_boundaries(self):
        text = "ANDROID正常。ROI（投入产出比）增长。GMV增长。"
        details = measure(text, {"terms": [{"term": "ROI", "explanation": at(text, "ROI（投入产出比）")}, {"term": "GMV"}]})
        self.assertEqual(row(details, "terms")["values"]["ratio"], .5)
        with self.assertRaisesRegex(ValueError, "no exact visible occurrence"):
            measure("ANDROID正常。", {"terms": [{"term": "ROI"}]})

    def test_claims_keep_missing_sources_and_quotes_in_denominator(self):
        text = "甲增长。乙下降。"
        details = measure(text, {"claims": [
            {"id": "a", "span": at(text, "甲增长。"), "source_index": 0, "source_quote": "甲增长"},
            {"id": "b", "span": at(text, "乙下降。"), "source_index": None, "source_quote": None}]}, sources=["甲增长"])
        self.assertEqual(row(details, "sources")["values"]["ratio"], .5)
        self.assertEqual(row(details, "quotes")["values"]["ratio"], .5)
        self.assertEqual(row(details, "quotes")["values"]["denominator"], 2)

    def test_numeric_literal_alignment_not_semantic_equivalence(self):
        text = "增长10%。另有0.1。"
        details = measure(text, {"numeric_fields": [
            {"span": at(text, "10%"), "expected_literal": "10 %", "source_index": 0, "source_quote": "10 %"},
            {"span": at(text, "0.1"), "expected_literal": "10 %", "source_index": 0, "source_quote": "10 %"}]}, sources=["10 %"])
        self.assertEqual(row(details, "numbers")["values"]["matched"], 1)
        self.assertEqual(len([s for s in details["signals"] if s["kind"] == "numeric_field"]), 1)

    def test_dates_invalid_conflicting_and_timezone_unchecked(self):
        text = "2026-02-30 2026-11-02 2026-11-01 2026-11-01T00:00:00Z"
        dates = [{"id": k, "span": at(text, q)} for k, q in zip("abcd", text.split())]
        details = measure(text, {"dates": dates, "time_order": [
            {"before": "a", "after": "b"}, {"before": "b", "after": "c"}, {"before": "c", "after": "d"}]})
        self.assertEqual(row(details, "dates")["values"]["invalid"], 1)
        self.assertEqual(row(details, "date_order")["values"], {"conflicts": 1, "unchecked": 2, "denominator": 3})

    def test_delimiters_do_not_become_grammar_errors(self):
        details = measure("正文（未闭合。`[`。")
        self.assertEqual(row(details, "delimiters")["values"]["occurrences"], 1)
        self.assertIsNone(row(details, "grammar")["values"])

    def test_opening_missing_answer_keeps_denominator(self):
        text = "先说结果。\n\n再说条件。"
        details = measure(text, {"opening": {"end": 5, "basis": "指定首段，不是真人耗时", "answers": [
            {"id": "a", "span": at(text, "先说结果。")}, {"id": "b", "span": at(text, "再说条件。")}, {"id": "c", "span": None}]}})
        self.assertEqual(row(details, "opening")["values"]["ratio"], 1 / 3)

    def test_no_geometry_is_unmeasured(self):
        details = measure("正文。")
        for key in ("screen_chars", "block_lines", "screens", "line_chars", "spacing"):
            self.assertEqual(row(details, key)["state"], "unmeasured")

    def test_geometry_is_recomputed_and_keeps_states_separate(self):
        text = "甲乙丙丁"
        page = {"state": "default", "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "capture_method": "synthetic geometry fixture, not actual browser evidence", "presentation_index": 0,
            "viewport_height": 100, "content_height": 150, "unmeasured_content": ["图片"],
            "lines": [{"id": "a", "span": at(text, "甲乙"), "y": 0, "height": 20, "font_size": 10, "line_height": 20, "block_id": "p", "paragraph_gap": 10},
                      {"id": "b", "span": at(text, "丙丁"), "y": 110, "height": 20, "font_size": 10, "line_height": 20, "block_id": "p"}]}
        details = measure(text, {"geometry": [page, {**page, "state": "expanded"}]}, presentation_count=1)
        self.assertEqual(row(details, "screens")["values"][0]["screens"], 1.5)
        self.assertEqual(row(details, "screen_chars")["values"][0]["first"], 2)
        self.assertEqual(row(details, "block_lines")["values"][0]["max"], 2)
        self.assertEqual(row(details, "spacing")["values"][0]["line_ratio_median"], 2)
        for bad, count in (({**page, "text_sha256": "stale"}, 1), (page, 0), ({**page, "viewport_height": float("nan")}, 1)):
            with self.assertRaises(ValueError):
                measure(text, {"geometry": [bad]}, presentation_count=count)

    def test_unknown_fields_and_duplicate_inventory_fail_closed(self):
        for supplied in ({"guessed_rate": .5}, {"terms": [{"term": "ROI"}, {"term": "ROI"}]}):
            with self.assertRaises(ValueError):
                measure("ROI。", supplied)

    def test_long_block_keeps_the_whole_block_not_just_first_sentence(self):
        text = "开头很短。" + "后文仍需解释。" * 30
        details = measure(text)
        signal = next(s for s in details["signals"] if s["kind"] == "long_block")
        self.assertEqual(signal["context"]["quote"], text)


class ReviewAndDeliveryTests(unittest.TestCase):
    def test_priority_review_is_mandatory_but_not_automatic_error(self):
        text = "日期未必确定。"
        details = measure(text)
        with self.assertRaisesRegex(ValueError, "no contextual review"):
            report.reviewed(text, details, {"groups": []}, [])
        result = report.reviewed(text, details, retained(details), [])
        self.assertEqual(result["review_summary"]["confirmed"], 0)
        self.assertEqual(row(result, "defensive_review")["values"]["confirmed_unnecessary"], 0)

    def test_issue_needs_a_related_evidenced_finding(self):
        text = "未必。另一段。"
        details = measure(text)
        review = {"groups": [{"signal_ids": details["review_signal_ids"], "decision": "issue", "reason": "需改", "finding_ids": ["F1"]}]}
        for findings in ([], [{"id": "F1", "evidence": [{"kind": "quote", **at(text, "另一段。") }]}]):
            with self.assertRaises(ValueError):
                report.reviewed(text, details, review, findings)

    def test_redundant_span_union_uses_same_visible_denominator(self):
        text = "**这不代表结果。**"
        details = measure(text)
        excess = at(text, "这不代表结果。")
        review = {"groups": [{"signal_ids": details["review_signal_ids"], "decision": "issue", "reason": "合成例中重复说明", "finding_ids": ["F1"],
                              "excessive_spans": [excess, excess]}]}
        result = report.reviewed(text, details, review, [{"id": "F1", "evidence": [{"kind": "quote", **excess}]}])
        self.assertEqual(row(result, "defensive_review")["values"]["ratio"], 1)
        self.assertEqual(row(result, "defensive_review")["values"]["confirmed_unnecessary"], 1)
        self.assertNotIn("counting_text", result)

    def test_required_defensive_review_is_not_truncated_by_sampling_budget(self):
        text = "\n\n".join(f"第{i}项未必。" for i in range(25))
        details = measure(text)
        self.assertEqual(len(details["review_signal_ids"]), 25)
        result = report.reviewed(text, details, retained(details), [])
        self.assertEqual(result["review_summary"]["unreviewed"], 0)
        self.assertEqual(row(result, "defensive_review")["values"]["pending"], 0)
        self.assertEqual(row(result, "defensive_review")["state"], "measured")

    def test_marked_original_preview_and_full_detail(self):
        text = "甲" * 220 + "未必。"
        details = measure(text)
        result = report.reviewed(text, details, retained(details), [])
        full = report.appendix(result)
        compact = report.appendix(result, preview_limit=8)
        self.assertIn("甲" * 220, full)
        self.assertNotIn("甲" * 220, compact)
        self.assertIn("**", full)
        self.assertIn("| 中文单字表外情况 | 缺少适用字表", compact)
        self.assertIn("完整原句见明细", compact)

    def test_csv_neutralizes_formula_but_json_keeps_original(self):
        text = "=未必。"
        details = measure(text)
        result = report.reviewed(text, details, retained(details), [])
        raw = report.csv_files(result)["sentences.csv"]
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
        self.assertEqual(rows[1][1], "'=未必。")
        self.assertEqual(result["signals"][0]["context"]["quote"], text)

    def test_output_integrity_and_blind_packet(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            free, _ = g.packet(f.run, "reader-free")
            for key in ("quantitative_measurement", "metric_review", "metrics_input", "review_signal_ids"):
                self.assertNotIn(key, json.dumps(free))
            _, _, verdict = f.reviews()
            result = g.finalize(argparse.Namespace(run=f.run, verdict=f.save("verdict.json", verdict)))
            self.assertEqual(result["overall_score"], 95)
            for filename in ("metrics-details.md", "metrics.csv", "sentences.csv"):
                self.assertTrue((f.run / filename).is_file())
            self.assertEqual(g.verify(argparse.Namespace(run=f.run))["status"], "verified")
            with (f.run / "metrics.csv").open("ab") as handle:
                handle.write(b"tampered")
            with self.assertRaisesRegex(g.Blocked, "Sealed"):
                g.verify(argparse.Namespace(run=f.run))

    def test_measurement_tampering_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            p = f.run / "metrics.json"
            altered = g.load(p)
            altered["visible_characters"] = 0
            p.write_bytes(g.encoded(altered))
            with self.assertRaisesRegex(g.Blocked, "Sealed"):
                g.read_run(f.run)

    def test_retained_candidates_do_not_change_a_score(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp, candidate_text="当前暂不发布。日期未必确定。回滚演练尚未完成。")
            self.assertGreater(len(g.load(f.run / "metrics.json")["signals"]), 0)
            _, _, verdict = f.reviews()
            result = g.calculate(f.run, f.manifest, verdict)
            self.assertEqual(result["overall_score"], 95)
            self.assertEqual(result["quantitative_details"]["review_summary"]["confirmed"], 0)

    def test_optional_inventory_is_bound_and_not_sent_to_reader(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            inventory = f.root / "metrics-input.json"
            inventory.write_bytes(g.encoded({"terms": [{"term": "回滚"}]}))
            run = f.root / "run-with-inventory"
            g.prepare(argparse.Namespace(task=f.task_path, artifact=f.candidate, run_dir=run, source=[f.source],
                original=[], presentation=[], benchmark=[], metrics_input=inventory))
            self.assertEqual(row(g.load(run / "metrics.json"), "terms")["values"]["denominator"], 1)
            free, _ = g.packet(run, "reader-free")
            self.assertNotIn("quantitative_measurement", free)
            self.assertNotIn("assets", free)
            inventory.write_bytes(g.encoded({"terms": []}))
            with self.assertRaisesRegex(g.Blocked, "Original input changed"):
                g.read_run(run)

