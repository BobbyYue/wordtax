"""Joint evaluation of Current Plan B vs F-Pattern Causal Readability models on:
1) New N=10 Dual-Blind F-Pattern & Skimming Benchmark (Flash + Pro consensus)
2) Historical N=88 Readability S-Curve Benchmark (22 unique docs x 4 blind runs)
"""
import json
import math
import pathlib
import statistics
from collections import defaultdict
import sys

EXP_DIR = pathlib.Path("<scratch>/155e5dd4-a1d6-4721-8beb-80eb2193a3a6/scratch/fpattern_readability_exp")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
import scoring  # noqa: E402

FLASH = [
    {"code": "Doc_01", "top_15s_yield": 48, "stay_prob": 42, "skim_locate": 86, "decode_clarity": 20, "effective_readability": 28},
    {"code": "Doc_02", "top_15s_yield": 95, "stay_prob": 95, "skim_locate": 96, "decode_clarity": 94, "effective_readability": 95},
    {"code": "Doc_03", "top_15s_yield": 42, "stay_prob": 76, "skim_locate": 78, "decode_clarity": 90, "effective_readability": 76},
    {"code": "Doc_04", "top_15s_yield": 92, "stay_prob": 94, "skim_locate": 95, "decode_clarity": 94, "effective_readability": 94},
    {"code": "Doc_05", "top_15s_yield": 50, "stay_prob": 48, "skim_locate": 44, "decode_clarity": 84, "effective_readability": 55},
    {"code": "Doc_06", "top_15s_yield": 72, "stay_prob": 86, "skim_locate": 88, "decode_clarity": 92, "effective_readability": 85},
    {"code": "Doc_07", "top_15s_yield": 88, "stay_prob": 55, "skim_locate": 46, "decode_clarity": 36, "effective_readability": 50},
    {"code": "Doc_08", "top_15s_yield": 24, "stay_prob": 28, "skim_locate": 30, "decode_clarity": 76, "effective_readability": 40},
    {"code": "Doc_09", "top_15s_yield": 54, "stay_prob": 56, "skim_locate": 52, "decode_clarity": 75, "effective_readability": 58},
    {"code": "Doc_10", "top_15s_yield": 96, "stay_prob": 95, "skim_locate": 96, "decode_clarity": 95, "effective_readability": 95},
]
PRO = [
    {"code": "Doc_01", "top_15s_yield": 46, "stay_prob": 44, "skim_locate": 66, "decode_clarity": 24, "effective_readability": 30},
    {"code": "Doc_02", "top_15s_yield": 95, "stay_prob": 95, "skim_locate": 96, "decode_clarity": 94, "effective_readability": 95},
    {"code": "Doc_03", "top_15s_yield": 34, "stay_prob": 74, "skim_locate": 74, "decode_clarity": 90, "effective_readability": 72},
    {"code": "Doc_04", "top_15s_yield": 93, "stay_prob": 92, "skim_locate": 97, "decode_clarity": 95, "effective_readability": 95},
    {"code": "Doc_05", "top_15s_yield": 26, "stay_prob": 40, "skim_locate": 32, "decode_clarity": 82, "effective_readability": 46},
    {"code": "Doc_06", "top_15s_yield": 42, "stay_prob": 84, "skim_locate": 90, "decode_clarity": 93, "effective_readability": 80},
    {"code": "Doc_07", "top_15s_yield": 74, "stay_prob": 54, "skim_locate": 46, "decode_clarity": 38, "effective_readability": 52},
    {"code": "Doc_08", "top_15s_yield": 22, "stay_prob": 30, "skim_locate": 26, "decode_clarity": 86, "effective_readability": 42},
    {"code": "Doc_09", "top_15s_yield": 54, "stay_prob": 58, "skim_locate": 50, "decode_clarity": 76, "effective_readability": 58},
    {"code": "Doc_10", "top_15s_yield": 94, "stay_prob": 94, "skim_locate": 96, "decode_clarity": 95, "effective_readability": 96},
]
(EXP_DIR / "blind_flash.json").write_text(json.dumps(FLASH, ensure_ascii=False, indent=2), encoding="utf-8")
(EXP_DIR / "blind_pro.json").write_text(json.dumps(PRO, ensure_ascii=False, indent=2), encoding="utf-8")

manifest = json.loads((EXP_DIR / "manifest.json").read_text("utf-8"))
f_map = {x["code"]: x for x in FLASH}
p_map = {x["code"]: x for x in PRO}

def calc_stats(preds, ys):
    n = len(ys)
    my, mp = sum(ys)/n, sum(preds)/n
    cov = sum((p-mp)*(y-my) for p,y in zip(preds,ys))
    vp = sum((p-mp)**2 for p in preds)
    vy = sum((y-my)**2 for y in ys)
    r = cov / math.sqrt(vp*vy) if vp*vy > 0 else 0.0
    mae = sum(abs(p-y) for p,y in zip(preds,ys)) / n
    rmse = math.sqrt(sum((p-y)**2 for p,y in zip(preds,ys)) / n)
    r2_raw = 1.0 - sum((p-y)**2 for p,y in zip(preds,ys)) / vy
    def rank(a):
        ix = sorted(range(len(a)), key=lambda i: a[i])
        out = [0.0]*len(a); i = 0
        while i < len(a):
            j = i
            while j+1 < len(a) and a[ix[j+1]] == a[ix[i]]: j += 1
            for t in range(i, j+1): out[ix[t]] = (i+j)/2.0 + 1.0
            i = j + 1
        return out
    rp, ry = rank(preds), rank(ys)
    mrp, mry = sum(rp)/n, sum(ry)/n
    sp = sum((a-mrp)*(b-mry) for a,b in zip(rp,ry)) / math.sqrt(sum((a-mrp)**2 for a in rp)*sum((b-mry)**2 for b in ry))
    # Count inversions
    inv = 0; tot = 0
    for i in range(n):
        for j in range(i+1, n):
            if abs(ys[i] - ys[j]) >= 1.5:
                tot += 1
                if (ys[i] - ys[j]) * (preds[i] - preds[j]) < 0:
                    inv += 1
    return dict(r=round(r,4), r2_lin=round(r*r,4), r2_raw=round(r2_raw,4), sp=round(sp,4), mae=round(mae,2), rmse=round(rmse,2), inv=f"{inv}/{tot}")

# Compute Current Plan B and New Causal F-Pattern Funnel on N=10
rows_10 = []
for m in manifest:
    c = m["code"]
    ei = m["e_inputs"]
    sc = m["scan"]
    fp = m["fpattern"]
    fl, pr = f_map[c], p_map[c]
    y_cons = (fl["effective_readability"] + pr["effective_readability"]) / 2.0

    # Current WordTax E1..E4 ratios
    r_e1 = 0.40 * ei["lead_hit"] + 0.32 * ei["roadmap_preview"] + 0.28 * ei["heading_nav"]
    r_e2 = 0.40 * ei["r_uniform"] + 0.40 * ei["r_coherence"] + 0.20 * ei["r_one_job"]
    r_e3 = 0.36 * (1.0 - sc["r_wall"]) + 0.24 * sc["s_anchor"] + 0.24 * ei["s_layout"] + 0.16 * ei["s_page"]
    r_e4 = 0.30 * ei["r_example_sub"] + 0.40 * ei["s_purity"] + 0.30 * ei["r_term"]

    cur = scoring.compute_effective_readability(r_e1, r_e2, r_e3, r_e4, scenario=m["scenario"])["E"]

    # New F-Pattern Causal Components (all built directly from existing 13 inputs + deterministic f_left_edge!)
    # 1) Top Bar (First-Screen 15s Yield): lead_hit (0.75) + first-screen layout cleanliness (0.25)
    e_top = 0.75 * ei["lead_hit"] + 0.25 * ei["s_layout"]
    # 2) Skim & Route Gate (Left-edge F-pattern -> Layer-Cake + Visual Carrying):
    #    - Navigation/Wayfinding (findability): heading_nav (0.45) + roadmap_preview (0.25) + f_left_edge (0.30)
    #    - Visual Carrying (no wall bounce): (1 - r_wall) (0.45) + s_layout (0.30) + f_left_edge (0.25)
    #    - Non-compensable serial gate between wayfinding & visual carrying (with 0.75 soft plateau)
    r_nav = 0.40 * ei["heading_nav"] + 0.20 * ei["roadmap_preview"] + 0.40 * fp["f_left_edge_score"]
    r_vis = 0.45 * (1.0 - sc["r_wall"]) + 0.30 * ei["s_layout"] + 0.25 * (sc["s_anchor"] * fp["f_left_edge_score"])
    # For short/single-section docs without walls, wayfinding & visual both act as survival gates
    # Note: P2_TopGood_BodyBad has r_wall=0.754 -> r_vis collapses even though top bullet has f_left=1.0!
    p_skim_stay = min(1.0, (0.50 * min(r_nav, r_vis) + 0.50 * (0.5 * r_nav + 0.5 * r_vis)) / 0.85)
    # Alternative clean pure-min route gate with 0.80 plateau:
    g_nav = min(1.0, r_nav / 0.80)
    g_vis = min(1.0, r_vis / 0.80)
    p_route_serial = min(g_nav, g_vis)
    p_route_geom = math.sqrt(g_nav * g_vis)

    # 3) In-Section Decoding (once reader lands in target section):
    #    Logical coherence (0.30) + Term clarity (0.35) + Wording purity (0.20) + Section focus/example (0.15)
    #    With mild bottleneck protection if jargon/coherence collapses (like Doc_01 Pretty_Jargon!)
    p_dec_lin = 0.30 * ei["r_coherence"] + 0.35 * ei["r_term"] + 0.20 * ei["s_purity"] + 0.15 * (0.5 * ei["r_one_job"] + 0.5 * ei["r_example_sub"])
    p_dec_bottleneck = min(p_dec_lin, min(ei["r_term"], ei["r_coherence"]) + 0.25)

    # Scenario alpha (how much value the top 15s bar alone delivers):
    # decision = 0.22, comprehension = 0.10 (ZERO ad-hoc +45% patch!)
    alpha = 0.10 if m["scenario"] == "comprehension" else 0.22

    # Model M1: Dual-Channel Causal Funnel (Geometric Route x Bottleneck Decode, NO ad-hoc patch!)
    # Includes realistic 0.15 skim floor for persistent readers who dig through ugly walls
    m1 = round(100.0 * (alpha * e_top + (1.0 - alpha) * (0.15 + 0.85 * p_route_geom) * p_dec_bottleneck))

    # Model M2: Dual-Channel Causal Funnel (Serial min(g_nav, g_vis) Route x Bottleneck Decode, NO ad-hoc patch!)
    m2 = round(100.0 * (alpha * e_top + (1.0 - alpha) * (0.15 + 0.85 * p_route_serial) * p_dec_bottleneck))

    # Model M3: Hybrid F-Pattern Upgrade on Plan B (replace s_anchor with s_anchor * f_left_edge, keep Plan B curve)
    r_e3_f = 0.36 * (1.0 - sc["r_wall"]) + 0.24 * (sc["s_anchor"] * fp["f_left_edge_score"]) + 0.24 * ei["s_layout"] + 0.16 * ei["s_page"]
    m3 = scoring.compute_effective_readability(r_e1, r_e2, r_e3_f, r_e4, scenario=m["scenario"])["E"]

    rows_10.append(dict(
        code=c, id=m["id"], scen=m["scenario"],
        fl=fl["effective_readability"], pr=pr["effective_readability"], y=y_cons,
        cur=cur, m1=m1, m2=m2, m3=m3,
        e_top=round(e_top*100), r_nav=round(r_nav*100), r_vis=round(r_vis*100), p_dec=round(p_dec_bottleneck*100),
        stay_bl=(fl["stay_prob"]+pr["stay_prob"])/2,
        skim_bl=(fl["skim_locate"]+pr["skim_locate"])/2,
        dec_bl=(fl["decode_clarity"]+pr["decode_clarity"])/2,
    ))

# Sort by blind consensus descending
rows_10.sort(key=lambda x: x["y"], reverse=True)
print("=== N=10 Dual-Blind F-Pattern & Skimming Benchmark (Sorted by Blind Consensus) ===")
print(f"{'ID':20s} | {'Scen':5s} | {'Flash':5s} {'Pro':4s} {'Cons':5s} | {'CurB':4s} {'M3+F':4s} {'M1_G':4s} {'M2_S':4s} | {'Top':3s} {'Nav':3s} {'Vis':3s} {'Dec':3s}")
for r in rows_10:
    print(f"{r['id']:20s} | {r['scen'][:5]:5s} | {r['fl']:5d} {r['pr']:4d} {r['y']:5.1f} | {r['cur']:4d} {r['m3']:4d} {r['m1']:4d} {r['m2']:4d} | {r['e_top']:3d} {r['r_nav']:3d} {r['r_vis']:3d} {r['p_dec']:3d}")

ys10 = [r["y"] for r in rows_10]
print("\n=== N=10 Benchmark Alignment Summary ===")
for name, key in [
    ("Inter-rater (Flash vs Pro)", "fl"),
    ("Current Plan B (with +45% patch)", "cur"),
    ("Plan B + F-Left Anchor only (M3)", "m3"),
    ("Causal Funnel Geom (M1, NO patch)", "m1"),
    ("Causal Funnel Serial (M2, NO patch)", "m2"),
]:
    preds = [r[key] for r in rows_10]
    target = [r["pr"] for r in rows_10] if key == "fl" else ys10
    st = calc_stats(preds, target)
    print(f"{name:38s} | r={st['r']:.4f} | R2_raw={st['r2_raw']:.4f} | Sp={st['sp']:.4f} | MAE={st['mae']:5.2f} | Inv={st['inv']}")

# Check mechanism correlations on N=10!
print("\n=== N=10 Causal Sub-Mechanism Validation ===")
print("Predicted Top vs Blind top_15s_yield:    r =", calc_stats([r["e_top"] for r in rows_10], [(f_map[r["code"]]["top_15s_yield"]+p_map[r["code"]]["top_15s_yield"])/2 for r in rows_10])["r"])
print("Predicted min(Nav,Vis) vs Blind stay:    r =", calc_stats([min(r["r_nav"], r["r_vis"]) for r in rows_10], [r["stay_bl"] for r in rows_10])["r"])
print("Predicted min(Nav,Vis) vs Blind skim:    r =", calc_stats([min(r["r_nav"], r["r_vis"]) for r in rows_10], [r["skim_bl"] for r in rows_10])["r"])
print("Predicted p_dec vs Blind decode_clarity: r =", calc_stats([r["p_dec"] for r in rows_10], [r["dec_bl"] for r in rows_10])["r"])

# Now test EXACT SAME M2 formula (with E1/E2/E3/E4 proxies) on historical 88 runs!
root88 = pathlib.Path("A-readability-scurve-88")
hrows = json.loads((root88 / "round1_56/blind_reviews_56.json").read_text("utf-8")) + \
        json.loads((root88 / "round2_balanced_32/blind_reviews_32.json").read_text("utf-8"))
by_doc = defaultdict(list)
for x in hrows:
    by_doc[(x["seed_key"], x["tier_label"], x["opaque_name"])].append(x)

h_ys, h_cur, h_m1, h_m2 = [], [], [], []
for k, grp in sorted(by_doc.items()):
    x0 = grp[0]
    r1, r2, r3, r4 = x0["E1"]/25.0, x0["E2"]/25.0, x0["E3"]/25.0, x0["E4"]/25.0
    h_ys.append(statistics.mean(g["effective_value_pct"] for g in grp))
    h_cur.append(scoring.compute_effective_readability(r1, r2, r3, r4, scenario="decision")["E"])
    g_nav = min(1.0, r1 / 0.80)
    g_vis = min(1.0, r3 / 0.80)
    p_dec = min(0.55*r2 + 0.45*r4, min(r2, r4) + 0.25)
    alpha = 0.22
    h_m1.append(100.0 * (alpha * r1 + (1.0 - alpha) * (0.15 + 0.85 * math.sqrt(g_nav * g_vis)) * p_dec))
    h_m2.append(100.0 * (alpha * r1 + (1.0 - alpha) * (0.15 + 0.85 * min(g_nav, g_vis)) * p_dec))

print("\n=== Historical 88-Run Cross-Check (N=22 unique docs x 4 blind reads) ===")
for name, preds in [
    ("Current Plan B", h_cur),
    ("Causal Funnel Geom (M1)", h_m1),
    ("Causal Funnel Serial (M2)", h_m2),
]:
    st = calc_stats(preds, h_ys)
    print(f"{name:38s} | r={st['r']:.4f} | R2_lin={st['r2_lin']:.4f} | R2_raw={st['r2_raw']:.4f} | Sp={st['sp']:.4f} | MAE={st['mae']:5.2f}")
PY