"""Fictional dependency and same-text continuation controls."""
import argparse
import copy
import tempfile
import unittest
from pathlib import Path

from test_grader import Fixture, g


class Readiness(unittest.TestCase):
    def test_partial_geometry_is_not_ready(self):
        plan = {"text_sha256": "fictional", "metrics": [{"id": "spacing", "label": "Spacing", "mode": "geometry", "excluded_reason": ""}]}
        result = g.measurement_preflight.build(plan, {"geometry": [{"state": "default"}]}, [], [],
            {"rows": [{"id": "spacing", "values": [{"state": "default", "text_coverage": .5, "unmeasured_content": [], "paragraph_ratio_median": None}]}]})
        self.assertEqual(result["metrics"][0]["state"], "partial")
        self.assertEqual(result["metrics"][0]["owner"], "page_collector")

    def test_one_readable_source_does_not_establish_all_dependencies(self):
        plan = {"text_sha256": "fictional", "metrics": [{"id": "sources", "label": "Sources", "mode": "input", "excluded_reason": ""}]}
        result = g.measurement_preflight.build(plan, {}, [{"usable": True}], [],
            {"rows": [{"id": "sources", "values": {"bound": 1, "denominator": 2, "complete": False}}]})
        self.assertEqual(result["metrics"][0]["state"], "partial")

    def test_page_and_source_gaps_do_not_loop_through_professional(self):
        specs = [{"id": key, "mode": "geometry" if key == "spacing" else "semantic"} for key in ("spacing", "claim_support", "visual_obstacles")]
        details = {"coverage": {"blocking_ids": [x["id"] for x in specs]}, "rows": [
            {"id": x["id"], "label": x["id"], "values": {"uncertain": 1}, "review_records": [{"status": "uncertain"}],
             "missing": {"reason_code": "missing_input"}} for x in specs]}
        preflight = {"sources": [{"usable": True}], "metrics": [{"id": x["id"], "state": "partial"} for x in specs]}
        result = g.measurement_preflight.repairable(details, preflight, {"metrics": specs})
        self.assertEqual(result["candidates"], [])
        self.assertEqual({x["owner"] for x in result["unavailable"]}, {"source_collector", "page_collector"})

    def test_missing_metrics_group_by_dependency_without_disappearing(self):
        details = {"coverage": {"blocking_ids": ["sources", "quotes", "spacing"]}, "rows": [
            {"id": key, "label": key, "missing": {"reason": "Fictional missing input"}} for key in ("sources", "quotes", "spacing")]}
        result = g.gap_recovery.build(details, {"text_sha256": "fictional"}, {})
        self.assertEqual((result["pending_metrics"], result["cause_count"]), (3, 2))
        self.assertEqual(sum(len(x["items"]) for x in result["groups"]), 3)

    def test_post_review_source_gap_is_routed_without_semantic_review_records(self):
        details = {"coverage": {"blocking_ids": ["sources"]}, "rows": [{"id": "sources", "label": "Sources",
            "values": {"complete": False, "bound": 1, "denominator": 2}, "missing": {"reason_code": "missing_input"}}]}
        preflight = {"sources": [{"usable": True}], "metrics": [{"id": "sources", "state": "awaiting_review"}]}
        result = g.measurement_preflight.repairable(details, preflight, {"metrics": [{"id": "sources", "mode": "input"}]})
        self.assertEqual(result["candidates"], [])
        self.assertEqual(result["unavailable"][0]["owner"], "source_collector")


class Continuation(unittest.TestCase):
    def test_changed_audience_text_policy_and_page_are_rejected(self):
        old = {"artifact_sha256": "same", "task": {"reader": "A", "policy": "strict"},
               "files": [{"role": "presentation", "sha256": "page", "snapshot": "old.png"}]}
        for change in ("text", "reader", "policy", "page"):
            new = copy.deepcopy(old)
            if change == "text": new["artifact_sha256"] = "changed"
            elif change in {"reader", "policy"}: new["task"][change] = "changed"
            else: new["files"][0]["sha256"] = "changed"
            with self.subTest(change=change), self.assertRaises(ValueError):
                g.continuation.mapping(old, new)

    def test_rebase_preserves_quotes_and_remaps_source_indexes(self):
        value = {"source_index": 0, "evidence": [{"file": "old.txt", "quote": "SYNTHETIC exact source", "start": 0, "end": 22}]}
        result = g.continuation.rebase(value, {"old.txt": "new.txt"}, {0: 2})
        self.assertEqual(result["source_index"], 2)
        self.assertEqual(result["evidence"][0]["quote"], value["evidence"][0]["quote"])
        self.assertEqual(result["evidence"][0]["file"], "new.txt")

    def test_real_cli_continuation_preserves_fictional_raw_reader(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            old = Fixture(a)
            _, _, verdict = old.reviews()
            g.finish(argparse.Namespace(run=old.run, verdict=old.save("final.json", verdict)))
            new = Fixture(b)
            result = g.continue_evaluation(argparse.Namespace(run=new.run, base_run=old.run, base_skill=g.ROOT))
            self.assertFalse(result["fresh_reader_trial"])
            previous = g.load(old.run / "reviews/reader-free.json")
            current = g.load(new.run / "reviews/reader-free.json")
            self.assertEqual((previous["summary"], previous["experience"], previous["context_id"]),
                             (current["summary"], current["experience"], current["context_id"]))
            receipt = g.load(new.run / "continuation/receipt.json")
            seed = g.load(new.run / "continuation/professional-seed.json")
            with self.assertRaisesRegex(ValueError, "Acknowledge"):
                g.professional(new.run, new.manifest, seed)
            seed["continuation_ack"] = {"receipt_sha256": g.digest((new.run / "continuation/receipt.json").read_bytes()),
                                        "inspected_sources": receipt["new_sources"], "reason": "SYNTHETIC unchanged content, test-only continuation"}
            g.professional(new.run, new.manifest, seed)

    def test_missing_previous_source_cannot_be_replaced_by_new_evidence(self):
        old = {"artifact_sha256": "same", "task": {}, "files": [{"role": "source", "sha256": "old", "snapshot": "old.txt"}]}
        new = {"artifact_sha256": "same", "task": {}, "files": [{"role": "source", "sha256": "new", "snapshot": "new.txt"}]}
        with self.assertRaises(ValueError):
            g.continuation.mapping(old, new)


if __name__ == "__main__":
    unittest.main()
