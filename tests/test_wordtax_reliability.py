"""Controlled counterexamples. Synthetic responses do not measure real readers."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from test_v2_value_model import V2Fixture, g


def high(scenario="decision"):
    a = g.v2_model.template(scenario=scenario)
    for k, v in a["content"].items():
        if v is None:
            a["content"][k] = 10 if k.startswith("s_") else 1
    a["content"]["accuracy_cap_reason"] = "合成对照，无硬伤"
    for section in a["readability"].values():
        for k in section:
            section[k] = 0 if k == "r_wall" else .95
    for p in a["probes"]:
        p.update(verdict="pass", finding="合成对照", evidence=["当前暂不发布。"])
    a["cognitive_gain"] = {"baseline_source": "unknown"}
    return a


class Reliability(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_reader_failure(self):
        f = V2Fixture(self.root)
        _, _, v = f.reviews(reader_answers={"decision": "可以发布"})
        v["tasks"][0].update(status="failed", rationale="理解反了")
        f.incomplete(v, validity="invalid")
        v.update(v2_assessment=high(), overall_reason="关键判断相反")
        v.pop("overall_score")
        res = g.finish(argparse.Namespace(run=f.run, verdict=f.save("v.json", v)))
        self.assertEqual(res["verification"], "verified")
        grade = g.load(f.run/"grade.json")
        self.assertIsNone(grade["overall_score"])
        self.assertEqual(grade["score_decision"]["branch"], "v2_blocked")
        self.assertEqual(grade["value_model"]["scores"]["V"], 95)
        html = g.render(argparse.Namespace(run=f.run, out_dir=self.root/"html", title="合成对照"))
        for path in (f.run/"report.md", Path(html["html"])):
            body = path.read_text()
            self.assertIn("暂缓发布", body)
            self.assertIn("关键任务 1/2", body)
            self.assertIn("可以发布", body)
            self.assertIn("读懂率", body)
            self.assertNotIn("可直接发布", body)
            self.assertNotIn("直接发布", body)
            self.assertNotIn("38.0/30", body)

    def test_strict_source_and_routing(self):
        f = V2Fixture(self.root, sub_scenario="tech_deep_dive", audience="expert")
        _, _, v = f.reviews()
        form = g.load(f.run/"forms/verdict.json")["v2_assessment"]
        self.assertEqual(form["scenario"], "comprehension")
        self.assertIn("s_insight", form["content"])
        a = high("comprehension")
        next(p for p in a["probes"] if p["id"] == "non_obvious")["evidence"] = ["原文没有这句话"]
        a["readability"]["wording_ledger"] = dict(bloated_examples=0, filler_hits=0, jargon_total=4, jargon_explained=0)
        v["v2_assessment"] = a
        v.pop("overall_score")
        vm = g.calculate(f.run, f.manifest, v)["value_model"]
        self.assertEqual(vm["inputs"]["content"]["s_insight"], 6.5)
        self.assertEqual(vm["probe_audit"]["evidence_grounding"]["unverified_quotes"], 1)
        self.assertEqual(vm["inputs"]["readability"]["E4"]["r_term"], 1)
        lite = g.lite_score(argparse.Namespace(artifact=f.candidate, assessment=f.save("a.json", a),
            profile="functional", audience="expert", sub_scenario="tech_deep_dive",
            out_md=None, html_out=None, title="test"))["value_model"]
        self.assertEqual(vm["scores"], lite["scores"])
        self.assertIn("/37.8", g.v2_model.describe_v2(vm)[1])
        self.assertIn("/53.3", g.v2_model.describe_v2(vm)[1])

    def test_unverified(self):
        for src in (None, "", "其他原文"):
            r = g.v2_probes.verify_probe_evidence([{"id":"test","evidence":["伪引文", "***"]}],src)
            self.assertEqual(r["verified_quotes"], 0)

    def test_counts(self):
        a = high()
        c = a["content"]
        c["accuracy_flaws"] = [{"severity":"core"}]
        self.assertEqual(g.v2_model.validate_assessment(a, scenario="decision", disabled_items=["s_insight"])["content"]["accuracy_cap"],83)
        c["flaws_core"] = 0
        with self.assertRaisesRegex(ValueError, "flaws_core"):
            g.v2_model.validate_assessment(a, scenario="decision", disabled_items=["s_insight"])

    def test_action_header(self):
        src = (g.ROOT/"evals/case-b.md").read_text()
        for text in (src, src.replace("| 工作 |","| 行动项 |")):
            self.assertEqual(g.content_verifiers.verify_action_elements(text)["action_count"],3)
        self.assertEqual(g.content_verifiers.verify_action_elements("| 工作 | 占比 |\n|---|---|\n| 数据分析 | 30% |")["action_count"],0)

    def test_reader_states_and_counts(self):
        req = [{"id": "a", "critical": True, "question": "发布？"},
               {"id": "b", "critical": False, "question": "说明？"}]
        for a, b, expected in [("partial","met","blocked"), ("unassessed","met","pending"),
                               ("met","failed","gaps"), ("met","met","met")]:
            items = [dict(id=k, status=v, rationale="测试", reader_answer_quote="原答")
                     for k, v in [("a",a), ("b",b)]]
            r = g.reader_result(req, items, {}, [], "valid", a == "unassessed")
            self.assertEqual(r["status"], expected)
            self.assertEqual((r["met"],r["total"]), (int(a=="met")+int(b=="met"),2))
        for args in [({"use":{"status":"blocked"}}, [], "valid"), ({},[{"status":"failed"}],"valid"),
                     ({},[],"partly_invalid")]:
            self.assertEqual(g.reader_result(req, items, *args, False)["status"], "blocked")

    def test_lite_unmeasured(self):
        f = V2Fixture(self.root)
        a = high()
        md = self.root/"lite.md"
        doc = self.root/"lite"
        vm = g.lite_score(argparse.Namespace(artifact=f.candidate, assessment=f.save("a.json", a),
            profile="functional", out_md=md, html_out=doc, title="test"))["value_model"]
        self.assertEqual(vm["reader_outcome"]["status"], "unmeasured")
        self.assertIsNone(vm["reader_outcome"]["met"])
        md_text = md.read_text()
        html_text = (doc/"evaluation.html").read_text()
        self.assertIn("Lite 静态预估（未盲读）", md_text)
        self.assertIn("可直接发布", md_text)
        self.assertNotIn("阅读结果未测。表达效率指数按稿面特征估算", md_text)
        self.assertIn('<span id="reader-outcome" class="wt-pill">Lite 静态预估 · 未盲读</span>', html_text)
        self.assertNotIn('<p id="reader-outcome" class="wt-banner-body">', html_text)
        for body in (md_text, html_text):
            self.assertNotIn("具体问题是什么（按严重度）", body)

    def test_single_equation_activates_rigor(self):
        text = "总量为 68 + 24 = 92。"
        v = g.content_verifiers.run_all(text, scenario="execution")
        self.assertEqual(v["arithmetic_closure"]["checked_count"], 1)
        self.assertTrue(g.v2_lenses.detect_conditional_items(text, "execution", verifiers_report=v)["r_numeric"]["active"])

    def test_legacy_gate_cannot_override_list(self):
        a = high()
        a["content"]["truth_gate"] = 0.4
        with self.assertRaisesRegex(ValueError, "truth_gate conflicts"):
            g.v2_model.validate_assessment(a, scenario="decision", disabled_items=["s_insight"])

    def test_new_version_and_all_routes(self):
        cfg = g.v2_lenses.load_config(g.ROOT)
        self.assertEqual(len(cfg["sub_scenarios"]), 22)
        for sub, card in cfg["sub_scenarios"].items():
            profile = "literary" if card["scenario"] == "aesthetic" else "functional"
            scan, route = g.strict_context(dict(profile=profile,sub_scenario=sub), "样文")
            a = g.v2_model.template(scan, route["scenario"], route["scorecard"])
            self.assertEqual(a["scenario"], card["scenario"])
            self.assertTrue(set(a["disabled_items"]).isdisjoint(a["content"]))
            self.assertAlmostEqual(sum(route["scorecard"]["weights"].values()), 100)
