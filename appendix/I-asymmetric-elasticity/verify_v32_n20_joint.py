"""Reproducible end-to-end verification of WordTax v3.2.0 (Two-Layer Causal Asymmetric Dynamic Cobb-Douglas)
against BOTH:
  1. N=20 Cross-Scenario Asymmetric Benchmark (appendix/I-asymmetric-elasticity, 5 scenarios x 4 archetypes,
     dual-blind Flash + Pro realistic-UX ratings, 40 total evaluations).
  2. N=10 Historical F-Pattern / Skimming Benchmark (appendix/H-fpattern-causal-readability, including P5_Pretty_Jargon).

Calls the LIVE production scripts/grader.py and scripts/scoring.py directly — zero mock formulas.
"""
import json
import pathlib
import subprocess
import sys
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
APP_I = ROOT / "appendix/I-asymmetric-elasticity"
APP_H = ROOT / "appendix/H-fpattern-causal-readability"
GRADER = ROOT / "scripts/grader.py"
sys.path.insert(0, str(ROOT / "scripts"))
import scoring


def pearson(x, y):
    return float(np.corrcoef(np.asarray(x, float), np.asarray(y, float))[0, 1])


def rankdata(a):
    order = np.argsort(a)
    ranks = np.empty_like(order, dtype=float)
    i, n = 0, len(a)
    while i < n:
        j = i
        while j + 1 < n and a[order[j + 1]] == a[order[i]]:
            j += 1
        avg = 0.5 * (i + j) + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman(x, y):
    return pearson(rankdata(x), rankdata(y))


def r2(yt, yp):
    yt, yp = np.asarray(yt, float), np.asarray(yp, float)
    return float(1.0 - np.sum((yt - yp) ** 2) / np.sum((yt - np.mean(yt)) ** 2))


def mae(yt, yp):
    return float(np.mean(np.abs(np.asarray(yt, float) - np.asarray(yp, float))))


def count_invs(yt, yp, tol=3.0):
    n, tot, inv = len(yt), 0, 0
    for i in range(n):
        for j in range(i + 1, n):
            if abs(yt[i] - yt[j]) > tol:
                tot += 1
                if (yt[i] - yt[j]) * (yp[i] - yp[j]) < 0:
                    inv += 1
    return inv, tot


def main():
    samples = json.loads((APP_I / "samples_full.json").read_text("utf-8"))
    br = json.loads((APP_I / "blind_ratings_n20.json").read_text("utf-8"))
    fm = {r["id"]: r for r in br["flash"]}
    pm = {r["id"]: r for r in br["pro"]}

    # Inter-rater reliability (Flash vs Pro)
    f_spot = [fm[s["id"]]["spot_score"] for s in samples]
    p_spot = [pm[s["id"]]["spot_score"] for s in samples]
    f_opt = [fm[s["id"]]["option_score"] for s in samples]
    p_opt = [pm[s["id"]]["option_score"] for s in samples]
    f_ab = [fm[s["id"]]["abandon_pct"] for s in samples]
    p_ab = [pm[s["id"]]["abandon_pct"] for s in samples]
    print("=== Flash vs Pro Inter-Rater Reliability (N=20) ===")
    print(f"  Spot_Score  : r={pearson(f_spot,p_spot):.4f} ρ={spearman(f_spot,p_spot):.4f} MAE={mae(f_spot,p_spot):.2f}")
    print(f"  Option_Score: r={pearson(f_opt,p_opt):.4f} ρ={spearman(f_opt,p_opt):.4f} MAE={mae(f_opt,p_opt):.2f}")
    print(f"  Abandon_Pct : r={pearson(f_ab,p_ab):.4f} ρ={spearman(f_ab,p_ab):.4f} MAE={mae(f_ab,p_ab):.2f}")

    # Live v3.2.0 scoring on N=20 via grader.py lite-score
    rows20 = []
    for s in samples:
        sid = s["id"]
        mdp = APP_I / "samples" / f"{sid}.md"
        ap = APP_I / "v31_ass" / f"{sid}.json"
        prof = "message" if s["scenario"] == "message" else "functional"
        scen = "decision" if s["scenario"] == "message" else s["scenario"]
        cmd = [
            sys.executable, "-B", str(GRADER), "lite-score",
            "--artifact", str(mdp), "--assessment", str(ap),
            "--profile", prof, "--audience", "peer", "--scenario", scen,
            *(["--sub-scenario", s["sub_scenario"]] if s["scenario"] not in ("message", "persuasion") else []),
            "--lang", "zh", "--title", s["title"],
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        out = json.loads(res.stdout)
        sc = out["value_model"]["scores"]
        rows20.append({
            "id": sid, "scenario": s["scenario"], "archetype": s["archetype"],
            "L": sc["E_doc_chars"], "C": sc["C"], "E": sc["E"], "V": sc["V"],
            "gs": sc["E_gamma_stay"], "gcd": sc["E_gamma_cd"],
            "profile_tag": sc["ore_shell_profile"],
            "spot": 0.5 * (fm[sid]["spot_score"] + pm[sid]["spot_score"]),
            "opt": 0.5 * (fm[sid]["option_score"] + pm[sid]["option_score"]),
            "ab": 0.5 * (fm[sid]["abandon_pct"] + pm[sid]["abandon_pct"]),
        })

    y20 = [r["spot"] for r in rows20]
    p20 = [r["V"] for r in rows20]
    o20 = [r["opt"] for r in rows20]
    c20 = [r["C"] for r in rows20]
    inv20, tot20 = count_invs(y20, p20, 3.0)
    ki = 0
    for sc in ("decision", "comprehension", "execution", "message", "persuasion"):
        sh = next(r for r in rows20 if r["scenario"] == sc and r["archetype"] == "short_ore")
        lo = next(r for r in rows20 if r["scenario"] == sc and r["archetype"] == "long_ore")
        ps = next(r for r in rows20 if r["scenario"] == sc and r["archetype"] == "pretty_shell")
        for a, b in ((sh, lo), (sh, ps), (lo, ps)):
            if abs(a["spot"] - b["spot"]) > 3.0 and (a["spot"] - b["spot"]) * (a["V"] - b["V"]) < 0:
                ki += 1

    print("\n=== LIVE Production WordTax v3.2.0 on N=20 ===")
    print(f"  V vs Spot_Score  : r={pearson(y20,p20):.4f} ρ={spearman(y20,p20):.4f} R²={r2(y20,p20):+.4f} MAE={mae(y20,p20):.2f} Inv={inv20}/{tot20} KeyInv={ki}/15")
    print(f"  C vs Option_Score: r={pearson(o20,c20):.4f} ρ={spearman(o20,c20):.4f}")
    for r in rows20:
        print(
            f"  {r['id']} {r['scenario']:13s} {r['archetype']:12s} L={r['L']:4d} "
            f"γs={r['gs']:.2f} γc={r['gcd']:.2f} | C={r['C']:4g} E={r['E']:3d}% V={r['V']:4g} | "
            f"Spot={r['spot']:5.1f} Opt={r['opt']:5.1f} Ab={r['ab']:4.1f}% | tag={r['profile_tag']}"
        )

    # Live v3.2.0 scoring on N=10 (Appendix H)
    man10 = json.loads((APP_H / "manifest.json").read_text("utf-8"))
    bf10 = {r["code"]: r for r in json.loads((APP_H / "blind_flash.json").read_text("utf-8"))}
    bp10 = {r["code"]: r for r in json.loads((APP_H / "blind_pro.json").read_text("utf-8"))}
    y10, p10 = [], []
    print("\n=== LIVE Production WordTax v3.2.0 on N=10 (Appendix H) ===")
    for m in man10:
        code = m["code"]
        ei = m["e_inputs"]
        sc = scoring.compute_value_score(
            cov_req=1.0, r_dry=1.0, r_claim=1.0, r_numeric=1.0, r_boundary=1.0,
            s_judgment=10.0, s_action=10.0, s_insight=10.0,
            lead_hit=ei["lead_hit"], roadmap_preview=ei["roadmap_preview"], heading_nav=ei["heading_nav"],
            r_uniform=ei["r_uniform"], r_coherence=ei["r_coherence"], r_one_job=ei["r_one_job"],
            r_wall=m["scan"]["r_wall"], s_anchor=m["scan"]["s_anchor"],
            s_layout=ei["s_layout"], s_page=ei["s_page"],
            r_example_sub=ei["r_example_sub"], s_purity=ei["s_purity"], r_term=ei["r_term"],
            r_trace=1.0, exempt_trace=True, f_left_edge=m["fpattern"]["f_left_edge_score"],
            scenario=m["scenario"], profile=m.get("profile", "functional"),
            doc_chars=m["scan"]["total_chars"],
        )
        tgt = 0.5 * (bf10[code]["effective_readability"] + bp10[code]["effective_readability"])
        y10.append(tgt)
        p10.append(sc["E"])
        print(f"  {m['id']:22s} L={m['scan']['total_chars']:4d} γs={sc['E_gamma_stay']:.2f} | Blind={tgt:5.1f} | v3.2={sc['E']:3d}")
    inv10, tot10 = count_invs(y10, p10, 3.0)
    print(f"  N=10 Summary: r={pearson(y10,p10):.4f} ρ={spearman(y10,p10):.4f} R²={r2(y10,p10):+.4f} MAE={mae(y10,p10):.2f} Inv={inv10}/{tot10}")


if __name__ == "__main__":
    main()
