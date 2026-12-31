"""Behavioral checks for the benchmark protocol. No invented human outcomes."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

spec = importlib.util.spec_from_file_location("wordtax_benchmark", Path(__file__).resolve().parents[1]/"evals/benchmark.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


class Benchmark(unittest.TestCase):
    def test_contrast_controls(self):
        results = bench.controls()
        self.assertEqual(results["discrimination"], dict(matched=7,total=7,rate=1.0))
        self.assertEqual(len(set(r["topic"] for r in results["rows"])),6)
        by_audience = {r["audience"]:r["winner"] for r in results["rows"] if r["topic"]=="audience"}
        self.assertEqual(by_audience, {"expert":"a", "general":"b"})

    def test_historical_replay(self):
        old = bench.historical()
        self.assertEqual(old["swap"]["total"],48)
        self.assertEqual(old["between_models"]["matched"],38)
        self.assertEqual(old["human_majority"]["matched"],9)
        self.assertEqual(old["ties"],1)
        self.assertEqual(old["ablation"]["regressions"],["Q3"])

    def test_blind_packet_protocol(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/"comparison"
            bench.export(out, 83)
            cases = bench.g.load(out/"key.json")
            rows = []
            for name, item in cases.items():
                packet = bench.g.load(out/"packets"/(name+".json"))
                self.assertFalse(set(packet) & {"winner","order","why","topic","expected"})
                for kind, reviewer, run in (("model","m","one"),("model","m","two"),
                                            ("model","n","one"),("human","synthetic","one")):
                    rows.append(dict(id=name,sha256=item["sha256"],kind=kind,reviewer=reviewer,
                                     run=run,winner="left",reason="synthetic protocol test"))
            result = bench.evaluate(out,rows)
            self.assertEqual(result["repeat"]["matched"],7)
            self.assertEqual(result["between_models"]["matched"],14)
            self.assertEqual(result["human_agreement"]["matched"],21)
            for bad in (rows[:-1],rows+[rows[0]], [dict(rows[0],sha256="stale")]+rows[1:]):
                with self.assertRaises(ValueError):
                    bench.evaluate(out,bad)

    def test_revision_requires_independent_complete_records(self):
        row = dict(kind="model",pair="1",task="a",audience="expert",question="条件？",
                   before=dict(status="partial",reader="a",quote="答一"),
                   after=dict(status="met",reader="b",quote="答二"))
        self.assertEqual(bench.revision([row])["delta_pp"],100)
        row["after"]["status"] = "failed"
        self.assertEqual(bench.revision([row])["regressions"],[dict(pair="1",task="a")])
        row["after"]["status"] = "unassessed"
        self.assertIsNone(bench.revision([row])["delta_pp"])
        row["after"]["reader"] = "a"
        with self.assertRaises(ValueError):
            bench.revision([row])
