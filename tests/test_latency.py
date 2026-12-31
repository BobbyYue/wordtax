"""Fictional controls: less transport and rework, identical checked content."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_grader import Fixture, g, ROOT


class Transport(unittest.TestCase):
    def test_unicode_source_refs_expand_exactly_and_unknown_paths_fail(self):
        value = {"role": "professional", "span": {"$unit": "S1"}, "source_quote": {"$text": {"file": "source", "start": 1, "end": 4}}}
        files = {"source": "甲乙🌟丁戊"}
        units = {"S1": {"start": 0, "end": 2, "quote": "甲乙"}}
        full = g.review_transport.expand(value, files, units)
        self.assertEqual(full["source_quote"], "乙🌟丁")
        self.assertEqual(full["span"], units["S1"])
        value["source_quote"]["$text"]["file"] = "../unbound"
        with self.assertRaises(ValueError): g.review_transport.expand(value, files, units)

    def test_reference_cannot_supply_identity_or_arbitrary_executable_expression(self):
        with self.assertRaises(ValueError):
            g.review_transport.expand({"context_id": {"$text": {"file": "x", "start": 0, "end": 1}}}, {"x": "a"}, {})
        with self.assertRaises(ValueError):
            g.review_transport.expand({"x": {"$text": {"file": "x", "start": 0, "end": 1}, "extra": "eval"}}, {"x": "a"}, {})

    def test_compaction_is_lossless_and_leaves_judgments_and_non_source_prose_unchanged(self):
        text = "SYNTHETIC source passage. " * 100
        value = {"role":"professional", "source_quote": text, "status":"uncertain", "reason":"SYNTHETIC exact uncertainty preserved"}
        compact, count = g.review_transport.compact(value, {"source": text})
        self.assertEqual(count, 1)
        self.assertEqual(g.review_transport.expand(compact, {"source": text}, {}), value)
        self.assertEqual(compact["status"], "uncertain")
        self.assertEqual(compact["reason"], value["reason"])

    def test_new_input_templates_never_supply_pass_or_empty_fact_inventories(self):
        value = g.draft_check.templates()
        self.assertNotEqual(value["event"]["status"], "pass")
        self.assertNotIn("annotations", value)
        self.assertNotIn("claims", value)

    def test_draft_check_reports_opening_event_and_anomaly_shape_errors_together(self):
        value = {"measurement_completion": {"inputs": {"opening": {"span": {}, "answers": {}}, "events": [{"id": "e1"}]},
                 "added_signal_review": {"groups": [{"matches": [{"kind": "source"}]}]}}}
        errors = g.draft_check.issues(value)
        self.assertGreaterEqual(len(errors), 10)
        self.assertTrue(any("opening" in x["path"] for x in errors))
        self.assertTrue(any("events" in x["path"] for x in errors))
        self.assertTrue(any("kind" in x["path"] for x in errors))


class PacketsAndRendering(unittest.TestCase):
    def test_full_and_compact_gap_views_keep_the_same_row_hash_and_statistics(self):
        row = {"id": "claim_support", "values": {"uncertain": 1}, "missing": {"reason": "SYNTHETIC unavailable source"},
               "review_records": [{"spans": [{"quote": "SYNTHETIC long text" * 200}]}]}
        details = {"rows": [row], "coverage": {"blocking_ids": ["claim_support"]}}
        compact = g.gap_impact.candidates(details)[0]
        full = g.gap_impact.candidates(details, full=True)[0]
        self.assertEqual((compact["sha256"],compact["values"]), (full["sha256"],full["values"]))
        self.assertNotIn("review_records",compact)
        self.assertIn("review_records",full)
        self.assertLess(len(json.dumps(compact)),len(json.dumps(full)))

    def test_exact_review_transport_can_be_frozen_without_changing_result(self):
        with tempfile.TemporaryDirectory() as temp:
            f = Fixture(temp)
            _, _, verdict = f.reviews()
            original = copy.deepcopy(verdict)
            quote = f.quote
            verdict["tasks"][0]["evidence"][0]["quote"] = {"$text": {"file":"artifact.txt", "start":quote["start"], "end":quote["end"]}}
            path = f.save("compact-verdict.json",verdict)
            result = g.finish(argparse.Namespace(run=f.run,verdict=path))
            self.assertEqual(result["overall_score"],95)
            self.assertTrue((f.run/"reviews/verdict-transport.json").exists())
            self.assertEqual(g.load(f.run/"reviews/verdict.json"),original)

    def test_renderer_preserves_all_metrics_and_sealed_download_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            f = Fixture(temp)
            _, _, verdict = f.reviews()
            g.finish(argparse.Namespace(run=f.run,verdict=f.save("v.json",verdict)))
            out=Path(temp)/"report"
            result=g.render(argparse.Namespace(run=f.run,out_dir=out,title="SYNTHETIC evaluation"))
            spec=importlib.util.spec_from_file_location("delivery",ROOT/"scripts/delivery_audit.py")
            audit=importlib.util.module_from_spec(spec);spec.loader.exec_module(audit)
            checked=audit.audit(f.run,Path(result["html"]),None)
            self.assertTrue(checked["html_checks"]["verified"], checked)
            self.assertEqual(checked["html_checks"]["metric_rows"],60)
            self.assertEqual((out/"assets/grade.json").read_bytes(),(f.run/"grade.json").read_bytes())
            with self.assertRaises(ValueError): g.render(argparse.Namespace(run=f.run,out_dir=out,title="replace"))

    def test_runtime_freeze_preserves_identity_and_uses_its_own_bundled_methods(self):
        with tempfile.TemporaryDirectory() as temp:
            f=Fixture(temp)
            run=Path(temp)/"frozen-run"
            args=["prepare","--task",str(f.task_path),"--artifact",str(f.candidate),"--source",str(f.source),"--run-dir",str(run),"--freeze-runtime"]
            result=g.freeze_runtime.prepare(ROOT,run,args)
            evaluator=Path(result["evaluator"])
            self.assertTrue(evaluator.is_file())
            self.assertEqual(g.load(run/"manifest.json")["implementation"],g.implementation())
            preflight=g.load(run/"measurement-preflight.json")
            self.assertIsInstance(preflight["metrics"],list)
            commands=[json.loads(line) for line in (run/"performance/commands.jsonl").read_text().splitlines()]
            self.assertTrue(all(x["wall_seconds"]>=0 for x in commands))
            self.assertIn("checks",commands[0])


class Profiling(unittest.TestCase):
    def test_shared_batch_timer_does_not_pretend_individual_metrics_are_measured(self):
        g.runtime_timing.start("synthetic")
        wrapped=g.runtime_timing.timed("shared",lambda: 7)
        self.assertEqual(wrapped(),7)
        with tempfile.TemporaryDirectory() as temp:
            g.runtime_timing.finish(Path(temp),"ok")
            data=json.loads((Path(temp)/"performance/commands.jsonl").read_text())
            self.assertEqual(data["checks"]["shared"]["calls"],1)
            self.assertNotIn("grammar",data["checks"])

    def test_optional_timing_write_failure_cannot_block_a_valid_result(self):
        g.runtime_timing.start("synthetic")
        with tempfile.TemporaryDirectory() as temp, patch.object(Path,"open",side_effect=PermissionError("SYNTHETIC read-only telemetry")):
            result=g.runtime_timing.finish(Path(temp),"ok")
            self.assertEqual(result["status"],"timing-unavailable")
