"""WordTax regression controls, masked comparisons and archived vote replay."""
import argparse
from collections import defaultdict
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import grader as g


def cases():
    for pair in g.load(ROOT / "evals/contrast.json"):
        for case in pair["cases"]:
            yield pair, case


def fraction(items):
    return {"matched": sum(items), "total": len(items),
            "rate": round(sum(items) / len(items), 4) if items else None}


def control(pair, side, audience):
    """Freeze synthetic reviewer judgments, then run the production routing and score code."""
    topic = pair["id"]
    text = pair[side]
    profile = pair["profile"]
    task = dict(profile=profile, sub_scenario=pair["sub"], audience=audience)
    scan, route = g.strict_context(task, text)
    a = g.v2_model.template(scan, route["scenario"], route["scorecard"])
    c, r = a["content"], a["readability"]
    for k in c:
        if c[k] is None:
            c[k] = 9 if k.startswith("s_") else .95
    c["accuracy_cap_reason"] = "合成评阅假设，详见对照集"
    for dim in r.values():
        for k in dim:
            if dim[k] is None:
                dim[k] = .90
    probes = {v["id"]:v for v in a["probes"]}
    for p in probes.values():
        p.update(verdict="pass", finding="固定程序对照", evidence=[text.splitlines()[0]])
    arithmetic = g.content_verifiers.verify_arithmetic_closure(text)
    if topic == "correctness":
        if arithmetic["mismatch_count"]:
            c["accuracy_flaws"].append(dict(severity="core", reason="购买率算错，改变放量决定"))
            c["r_numeric"] = 0
            r["E3"].update(s_layout=1, s_anchor=1)
    elif topic == "insight" and side == "b":
        probes["non_obvious"].update(verdict="fail", finding="未区分渠道迁移和预算减少")
    elif topic == "scaffold" and side == "a":
        c["cov_req"] = .50
        probes["delete_impact"].update(verdict="fail", finding="重复强调重要性，缺少逐人计算")
    elif topic == "audience":
        r["wording_ledger"] = dict(jargon_total=1, jargon_explained=int(side=="b"),
                                    bloated_examples=0, filler_hits=0)
        # Same small lookup cost for the longer lead, regardless of reader.
        r["E1"]["lead_hit"] = .75 if side == "b" else 1
    elif topic == "portrait" and side == "a":
        c["r_claim"] = 0
        c["accuracy_flaws"].append(dict(severity="core", reason="笔记无引语或动机记载"))
    elif topic == "condition" and side == "b":
        c["cov_req"] = .5
        probes["boundary_counterexample"].update(verdict="fail", finding="把演练当作充分条件")
    vm = g.v2_model.evaluate(a, g.load(ROOT/"config/profiles.json")["profiles"][profile], g.scoring,
        profile, scenario=route["scenario"], sub_scenario=pair["sub"], audience=route["audience"],
        conditional_active=route["conditional_decisions"], source_text=text)
    return {k:vm["scores"][k] for k in ("C","E","V","accuracy_cap","content_weights")}


def controls():
    rows = []
    for p, c in cases():
        a, b = (control(p, k, c["audience"]) for k in "ab")
        if a["content_weights"] != b["content_weights"]:
            raise ValueError("Different scorecards within pair " + p["id"])
        winner = "a" if a["V"] > b["V"] else "b" if b["V"] > a["V"] else "tie"
        rows.append(dict(topic=p["id"], audience=c["audience"], a=a, b=b, winner=winner,
                         expected=c["winner"], correct=winner == c["winner"]))
    return dict(version=g.v2_model.MODEL_VERSION, source="synthetic_assessor_controls",
                discrimination=fraction([r["correct"] for r in rows]), rows=rows)


def historical():
    """Match by underlying doc and unordered variants, never by display side."""
    base = ROOT/"appendix/C-expression-weights-and-human-ranking"
    raw = g.load(base/"raw_subagent_outputs.json")
    key = g.load(base/"secret_key.json")["duel_key"]
    human = g.load(base/"wordtax_human_blind_votes_2026-12-09.json")["votes"]
    votes = defaultdict(dict)
    for doc, mapping in key.items():
        for model in ("flash","pro"):
            block = raw[doc+"_"+model]
            if len(block) != len(mapping) or {x["pair_id"] for x in block} != set(mapping):
                raise ValueError("Incomplete or duplicate archived pair")
            for v in block:
                side = mapping[v["pair_id"]]
                pair = (doc, *sorted(side.values()))
                votes[pair][model,side["A"]] = side[v["winner"]]
    if len(votes)!=24 or any(len(v)!=4 for v in votes.values()):
        raise ValueError("Incomplete mirrored design")
    repeat, cross, human_rows = [], [], []
    for (doc,x,y),v in votes.items():
        for m in ("flash","pro"):
            repeat.append(v[m,x] == v[m,y])
        for first in (x,y):
            cross.append(v["flash",first] == v["pro",first])
    if len(human)!=12 or len({h["id"] for h in human})!=12:
        raise ValueError("Incomplete or duplicate human judgments")
    for h in human:
        pair = (h["doc"], *sorted((h["left_var"],h["right_var"])))
        if pair not in votes or h["winner_var"] != h[{"L":"left_var","R":"right_var"}[h["winner_side"]]]:
            raise ValueError("Human vote does not match key")
        v = list(votes[pair].values())
        wins = v.count(h["winner_var"])
        human_rows.append(dict(id=h["id"],pair=pair,matched_votes=wins,
                               majority="tie" if wins==2 else "agree" if wins>2 else "disagree"))
    batch = ROOT/"appendix/F-counterfactual-ablation/ab_probe_experiment/blind_run_pack/results_batch.json"
    questions = g.load(batch)["question_scores"]
    if not questions or len({q["question_id"] for q in questions}) != len(questions):
        raise ValueError("Invalid ablation questions")
    changes = {q["question_id"]:round(q["ablated_score"]-q["orig_score"],4) for q in questions}
    ablation = dict(source="appendix_F_batch_delete", before=fraction([q["orig_score"]==1 for q in questions]),
                    after=fraction([q["ablated_score"]==1 for q in questions]), changes=changes,
                    regressions=[k for k,d in changes.items() if d<0])
    return dict(source="archived_2026_12_appendix_C", swap=fraction(repeat), ablation=ablation,
                between_models=fraction(cross),
                human_majority=fraction([r["majority"]=="agree" for r in human_rows]),
                ties=sum(r["majority"]=="tie" for r in human_rows), human_rows=human_rows)


def export(out, seed):
    """Write neutral review packets separately from the administrator's answer key."""
    rng = random.Random(seed)
    out.mkdir(parents=True,exist_ok=False)
    packets = out/"packets"
    packets.mkdir()
    items = list(cases())
    rng.shuffle(items)
    key = {}
    for i,(p,c) in enumerate(items):
        name = f"P{i+1:02}"
        order = rng.choice(["ab","ba"])
        obj = dict(id=name, profile=p["profile"], sub_scenario=p["sub"], audience=c["audience"],
                   source=p["source"],question=p["question"],left=p[order[0]],right=p[order[1]])
        data = g.encoded(obj)
        (packets/(name+".json")).write_bytes(data)
        key[name] = dict(topic=p["id"], order=order, winner=c["winner"],sha256=sha256(data).hexdigest())
    (out/"key.json").write_bytes(g.encoded(key))
    return {"packets":len(key), "directory":str(packets)}


def evaluate(out, records):
    key = g.load(out/"key.json")
    runs = defaultdict(dict)
    if not records:
        raise ValueError("No blind responses")
    for row in records:
        name = row["id"]
        if name not in key or not name.startswith("P") or not name[1:].isdigit():
            raise ValueError("Unknown response ID")
        item = key[name]
        digest = sha256((out/"packets"/(name+".json")).read_bytes()).hexdigest()
        if digest != item["sha256"] or row["sha256"] != digest:
            raise ValueError("Wrong packet version")
        kind, model, run = row["kind"], row["reviewer"], row["run"]
        rating = row["winner"]
        batch = runs[kind,model,run]
        if (kind not in ("human","model") or not model or not run or not row.get("reason","").strip()
                or name in batch or rating not in ("left","right","tie")):
            raise ValueError("Invalid or duplicate blind response")
        batch[name] = "tie" if rating=="tie" else item["order"][int(rating=="right")]
    stats = {k:[] for k in ("discrimination","repeat","between_models","human_agreement")}
    for (kind,_,_),batch in runs.items():
        if set(batch)!=set(key):
            raise ValueError("Missing questions in blind response")
        if kind=="model":
            stats["discrimination"].extend(v==key[k]["winner"] for k,v in batch.items())
    for a,b in combinations(runs,2):
        if a[0]==b[0]=="human":
            continue
        field = "human_agreement" if a[0]!=b[0] else "repeat" if a[1]==b[1] else "between_models"
        stats[field].extend(runs[a][k]==runs[b][k] for k in key)
    return {k:fraction(v) for k,v in stats.items()}


def revision(rows):
    """Compare the same frozen task set and audience with different first readers."""
    if not rows:
        return {"pairs":0,"delta_pp":None}
    seen = set()
    for r in rows:
        k=(r["pair"],r["task"])
        if k in seen or not all(k) or not r["audience"] or not r["question"]:
            raise ValueError("Duplicate or unspecified task")
        seen.add(k)
        for phase in ("before","after"):
            t = r[phase]
            if not t["reader"] or not t["quote"] or t["status"] not in ("met","partial","failed","unassessed"):
                raise ValueError("Invalid reader record")
        if r["before"]["reader"]==r["after"]["reader"]:
            raise ValueError("Use independent first readers")
    if len({(r["audience"],r["kind"]) for r in rows})!=1 or rows[0]["kind"] not in ("human","model"):
        raise ValueError("Do not mix cohorts")
    rates = {phase:fraction([r[phase]["status"]=="met" for r in rows]) for phase in ("before","after")}
    missing = sum(r[p]["status"]=="unassessed" for p in ("before","after") for r in rows)
    delta = 100*(rates["after"]["matched"]-rates["before"]["matched"])/len(rows)
    before_ids = {r["before"]["reader"] for r in rows}
    after_ids = {r["after"]["reader"] for r in rows}
    if before_ids & after_ids:
        raise ValueError("First readers must not overlap between versions")
    rank = {"failed":0,"partial":1,"met":2}
    regressions = [dict(pair=r["pair"], task=r["task"]) for r in rows
                   if r["before"]["status"] in rank and r["after"]["status"] in rank
                   and rank[r["before"]["status"]] > rank[r["after"]["status"]]]
    return dict(**rates, pairs=len(rows), unassessed=missing, regressions=regressions,
                delta_pp=None if missing else round(delta,2))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("mode", choices=["controls","historical","export","evaluate","revision"])
    parser.add_argument("--dir",type=Path)
    parser.add_argument("--responses",type=Path)
    parser.add_argument("--seed",type=int,default=251214)
    a=parser.parse_args()
    if a.mode in ("evaluate","export") and not a.dir:
        parser.error("--dir required")
    if a.mode in ("evaluate","revision") and not a.responses:
        parser.error("--responses required")
    result={"controls":controls,"historical":historical,"export":lambda:export(a.dir,a.seed),
            "evaluate":lambda:evaluate(a.dir,g.load(a.responses)),
            "revision":lambda:revision(g.load(a.responses))}[a.mode]()
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if a.mode=="controls" and not all(r["correct"] for r in result["rows"]):
        sys.exit(1)


if __name__=="__main__":
    main()
