"""Compact transport must expand to identical coverage and grading evidence."""
import copy
import json
import tempfile
import unittest

from test_grader import Fixture, g


class UnitReferences(unittest.TestCase):
    def test_order_holes_and_nonsequential_ids_round_trip(self):
        ids = ["S00001", "S00002", "S00003", "S00005", "Q05", "B00001", "B00002", "B00003"]
        refs = g.unit_refs.compact(ids)
        self.assertEqual(refs, ["S00001..S00003", "S00005", "Q05", "B00001..B00003"])
        self.assertEqual(g.unit_refs.expand(refs, ids), ids)

    def test_invalid_oversized_unknown_and_duplicate_ranges_block(self):
        allowed = ["S00001", "S00002", "S00003", "S00005"]
        cases = [["S00001..S00005"], ["S00001..B00003"], ["S00003..S00001"],
                 ["S00000..S99999"], ["S00001..S00003", "S00002"],
                 ["S00001", "S00001"], ["S1..S3"], ["*"], [None]]
        for refs in cases:
            with self.subTest(refs=refs), self.assertRaises(ValueError):
                g.unit_refs.expand(refs, allowed)

    def test_no_implicit_selection(self):
        for refs in (None, "all", {"all": True}):
            with self.subTest(refs=refs), self.assertRaises(ValueError):
                g.unit_refs.expand(refs, ["S00001"])
        self.assertEqual(g.unit_refs.expand([], ["S00001"]), [])


class CompactReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.f = Fixture(temp.name)
        self.professional, self.reader, self.full = self.f.reviews()

    def compact(self, completion):
        result = copy.deepcopy(completion)
        for collection in (result["annotations"], result["inventory_audits"]):
            for item in collection.values():
                for group in item.get("groups", []):
                    group["unit_ids"] = g.unit_refs.compact(group["unit_ids"])
        return result

    def test_complete_grade_reports_and_csv_are_identical(self):
        original = copy.deepcopy(self.professional["measurement_completion"])
        packed = self.compact(original)
        a = g.metric_completion(self.f.run, self.f.manifest, self.professional, g.metric_review(self.f.run, self.professional))
        p = {**self.professional, "measurement_completion": packed}
        b = g.metric_completion(self.f.run, self.f.manifest, p, g.metric_review(self.f.run, p))
        self.assertEqual(a, b)
        self.assertEqual(self.professional["measurement_completion"], original)
        full = copy.deepcopy(self.full)
        full["measurement_completion"] = packed
        direct = g.calculate(self.f.run, self.f.manifest, self.full)
        compact = g.calculate(self.f.run, self.f.manifest, full)
        self.assertEqual(direct, compact)
        self.assertEqual(g.report(direct), g.report(compact))
        self.assertEqual(g.detail_files(direct), g.detail_files(compact))

    def test_compact_completion_preserves_all_four_profiles(self):
        for profile in ("functional", "literary", "creative", "message"):
            with self.subTest(profile=profile), tempfile.TemporaryDirectory() as temp:
                fixture = Fixture(temp, profile=profile)
                professional, _, full = fixture.reviews()
                value = copy.deepcopy(full)
                value["measurement_completion"] = self.compact(professional["measurement_completion"])
                a = g.calculate(fixture.run, fixture.manifest, full)
                b = g.calculate(fixture.run, fixture.manifest, value)
                self.assertEqual(a, b)
                self.assertEqual(g.detail_files(a), g.detail_files(b))

    def test_dynamic_ranges_use_actual_inventory_not_sentence_ids(self):
        plan = g.load(self.f.run / "metric-plan.json")
        completion = {"annotations": {"term_adequacy": {"groups": [
            {"unit_ids": ["T00001..T00003"], "status": "uncertain", "reason": "Synthetic unresolved definitions"}
        ]}}, "inventory_audits": {}}
        supplied = {"terms": [{"id": "a"}, {"id": "b"}, {"id": "c"}]}
        result = g.metric_contract.expand_completion(completion, plan, supplied, g.unit_refs)
        self.assertEqual(result["annotations"]["term_adequacy"]["groups"][0]["unit_ids"], ["T00001", "T00002", "T00003"])
        self.assertEqual(result["annotations"]["term_adequacy"]["groups"][0]["status"], "uncertain")
        completion["annotations"]["term_adequacy"]["groups"][0]["unit_ids"] = ["T00001..T00004"]
        with self.assertRaises(ValueError):
            g.metric_contract.expand_completion(completion, plan, supplied, g.unit_refs)

    def test_missing_metric_cannot_be_hidden_by_range(self):
        value = copy.deepcopy(self.professional)
        value["measurement_completion"] = self.compact(value["measurement_completion"])
        value["measurement_completion"]["annotations"].pop("grammar")
        with self.assertRaises(g.Blocked):
            g.professional(self.f.run, self.f.manifest, value)

    def test_ineligible_unknown_range_cannot_pass(self):
        for refs in (["B00001..B00003"], ["S00001..S99999"], ["S00001", "S00001"]):
            value = copy.deepcopy(self.professional)
            value["measurement_completion"]["annotations"]["grammar"]["groups"][0]["unit_ids"] = refs
            with self.subTest(refs=refs), self.assertRaises(g.Blocked):
                g.professional(self.f.run, self.f.manifest, value)

    def test_range_does_not_turn_issue_into_unsupported_pass(self):
        value = copy.deepcopy(self.professional)
        group = value["measurement_completion"]["annotations"]["grammar"]["groups"][0]
        group["unit_ids"] = g.unit_refs.compact(group["unit_ids"])
        group["status"] = "issue"
        group["finding_ids"] = ["unknown"]
        with self.assertRaises(g.Blocked):
            g.professional(self.f.run, self.f.manifest, value)

    def test_packet_is_lossless_and_reader_packet_stays_blind(self):
        packet = g.packet(self.f.run, "professional")[0]
        plan = g.load(self.f.run / "metric-plan.json")
        view = packet["metric_plan"]
        self.assertEqual(set(view["units"]), set(plan["units"]))
        for compact, original in zip(view["metrics"], plan["metrics"]):
            if "unit_ids" in original:
                self.assertEqual(g.unit_refs.expand(compact["unit_ids"], original["unit_ids"]), original["unit_ids"])
        free = g.packet(self.f.run, "reader-free")[0]
        self.assertEqual(free["artifact_text"], self.f.text)
        for field in ("metric_plan", "requirements", "response_form", "quantitative_measurement"):
            self.assertNotIn(field, free)

    def test_forms_have_exact_packet_binding_and_no_automatic_pass(self):
        for role in ("professional", "reader-free", "reader-tasks", "verdict"):
            form = g.load(self.f.run / ("forms/" + role + ".json"))
            self.assertEqual(form["packet_sha256"], g.packet(self.f.run, role)[1])
            self.assertEqual(form["artifact_sha256"], self.f.manifest["artifact_sha256"])
        form = g.load(self.f.run / "forms/professional.json")
        self.assertTrue(all(d["status"] == "pending" and d["score"] is None for d in form["dimensions"]))
        self.assertEqual(form["measurement_completion"]["inputs"], {})
        self.assertEqual(form["measurement_completion"]["inventory_audits"], {})
        form["context_id"] = "synthetic-professional-context"
        with self.assertRaises(g.Blocked):
            g.professional(self.f.run, self.f.manifest, form)
        v = g.load(self.f.run / "forms/verdict.json")
        v["context_id"] = "synthetic-professional-context"
        with self.assertRaises(g.Blocked):
            g.calculate(self.f.run, self.f.manifest, v)

    def test_form_not_a_second_answer_channel_for_blind_reader(self):
        for role in ("reader-free", "reader-tasks"):
            form = g.load(self.f.run / ("forms/" + role + ".json"))
            serialized = json.dumps(form, ensure_ascii=False)
            self.assertNotIn("expected", serialized)
            self.assertNotIn("measurement_completion", serialized)
            self.assertNotIn("ratings", serialized)
            self.assertNotIn("synthetic-professional-context", serialized)

    def test_tampered_form_still_blocks_next_transition(self):
        (self.f.run / "forms/reader-free.json").write_text("{}")
        with self.assertRaisesRegex(g.Blocked, "Sealed"):
            g.read_run(self.f.run)


if __name__ == "__main__":
    unittest.main()
