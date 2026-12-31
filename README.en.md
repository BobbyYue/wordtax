# WordTax (v3.4.0)

[简体中文](README.md) · **English**

**Core Takeaway**: WordTax separates **substance (`Content C`)** from **absorption (`Readability E_eff`)**, measures delivery loss (**`Tax = C − C × E_eff`**), and ranks 1-to-1 fixes by `ΔV`.

Pure **Python 3.9+ stdlib** (zero pip deps) for Codex, Claude Code, Cursor, and Antigravity; **`21/21` dual-blind match** on 44 public docs.

Roadmap: [Examples](#live-examples) → [Install](#quick-install) → [Scoring Math](#sandwich-pipeline) → [Textbooks](#interactive-textbooks) → [Limits](#scope--known-limits).

---

## Live Examples

Every report is a **zero-CDN offline HTML** file showing the score waterfall, 22-metric audit ledger, and 1-to-1 rewrites:

| Case | Bottleneck Tested | Score (`V = C × E`) | Files & Offline HTML |
| :--- | :--- | :--- | :--- |
| **Buried Ore** | 600-char wall; layout edit recovers `+47` pts | Draft `87 × 45% = 39`<br>Fixed `89 × 97% = 86` | [Draft](examples/zh-warehouse-decision/draft.md) · [Fixed](examples/zh-warehouse-decision/revised.md)<br>[Draft HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/zh-warehouse-decision/draft-diagnosis.html) · [Diff HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/zh-warehouse-decision/revision-comparison.html) |
| **Pretty Slop** | Crisp tables hiding math error & overclaim | `1.9 × 92% = 1.8` (`Hold`) | [Sample](examples/zh-pretty-slop-trap/document.md)<br>[Report HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/zh-pretty-slop-trap/diagnosis-report.html) |
| **EN Postmortem** | Solid proof; flags double-negative hedge | `88 × 94% = 82` (Tax `−6`) | [Postmortem](examples/en-cache-postmortem/document.md)<br>[Report HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/en-cache-postmortem/diagnosis-report.html) |

---

## Quick Install

**Step 1 · Clone into your shared skills folder** (zero `pip install` needed):

```bash
mkdir -p ~/.agents/skills
git clone https://github.com/BobbyYue/wordtax.git ~/.agents/skills/wordtax
```

**Step 2 · Prompt your agent in plain English or Chinese** (report language matches your prompt):

```text
Use wordtax to grade this RFC for engineering peers, generate the offline HTML diagnosis report, and list the top 2 edits by score gain.
```

- **Host-specific paths**: Clone or symlink into `~/.claude/skills/wordtax`, `~/.codex/skills/wordtax`, or `.cursor/skills/wordtax`.
- **Offline self-test**: Run `python3 -B -m unittest discover -s tests -p 'test_*.py'` to execute all 554 stdlib unit tests.

---

## Common Workflows

State your goal naturally; the agent loads only the required playbook on demand:

| Goal | Prompt Example | Pipeline Triggered |
| :--- | :--- | :--- |
| **Grade Draft** | "Score this RFC with `wordtax` for peers." | Layout/math scan → quoted probes → Python `ΔV` |
| **Surgical Fix** | "Rewrite per `wordtax` fixes; show diff HTML." | `≤ 1.05×` length cap & anti-inflation check |
| **Low-Tax Draft** | "Draft a memo with `wordtax` rules & check." | [Authoring guide](references/authoring-checklist.md) + `lite-scan` gate |
| **Fluff Ablation** | "Run `wordtax` ablation blind test on bloat." | Deletes fluff; isolated subagent caps purity |

---

## Sandwich Pipeline

**Core Mechanism**: Raw LLM-as-a-Judge grading suffers from formatting halo bias, double penalties, and math drift; WordTax forces **the LLM to extract evidence while Python owns every equation**.

```mermaid
flowchart LR
    A["1. Python lite-scan<br/>Layout, math & clause scan<br/>Single-scenario contract"] --> B["2. AI Agent Evidence<br/>Verbatim source quotes<br/>4D objective count ledgers"]
    B --> C["3. Python lite-score<br/>Substring & dedup gates<br/>Deterministic score & ROI"]
    C --> D["4. Offline HTML Report<br/>Score waterfall + 3-track fixes"]
```

- **Zero Context Drift**: [SKILL.md](SKILL.md) is 7.5 KB (81 lines); `README`, `examples/`, and `appendix/` never enter model context.
- **Self-Healing Dedup Gate**: Blaming the same quote under both Content and Readability raises a hard validation error.
- **Counterfactual ROI Ranking**: `scoring.py` simulates fixing one lever at a time and orders edits by exact `ΔV` gain.

---

## 3-Factor Content Score

**Formula Rationale**: Subtractive penalties collapse poor drafts to zero; WordTax multiplies three strictly positive factors (keeping 1-decimal precision below 10 points):

$$C = \operatorname{round}\!\left(C_{\text{ladder}} \times G_{\text{purity}} \times G_{\text{trust}}\right)$$

$$C_{\text{ladder}} = W_1 r_1 + W_2 \tilde{r}_1 r_2 + W_3 \tilde{r}_1 \tilde{r}_2 r_3, \quad G_{\text{purity}} = \frac{C_{\text{ladder}}}{C_{\text{ladder}} + 1.5 P_{\text{bloat}}}, \quad G_{\text{trust}} = e^{-0.19(n_{\text{core}} + 1.8 n_{\text{over}})^{1.5}} \cdot 0.15^m$$

| Factor | Key Parameters | Failure Solved | Empirical Anchor |
| :--- | :--- | :--- | :--- |
| **Nested Ladder** | Gates $\tilde{r}_1, \tilde{r}_2$; `90%` cap | Blocks insight padding when base fails | [Appendix G](appendix/G-nested-ladder-v3/) (`0/15` inv) |
| **SNR Purity** | `λ = 1.5`; `≤ 10%` free | Smoothly decays macro paragraph bloat | [Appendix J](appendix/J-unified-3factor-v33/README.md) (`R² = +0.985`) |
| **Trust Decay** | Overclaim `1.8`; fake `0.15` | Unifies math flaws & unverified claims | [Appendix J](appendix/J-unified-3factor-v33/README.md) (`21/21` match) |

- **Substring-Verified Depth**: Claiming `Attribution` or `Decision` rungs requires exact source quotes for mechanism, ruled-out causes, and reversal triggers.

---

## Reading Funnel & Syntax

**Orthogonal Split**: Readability models how readers scan the top, skim left edges, and decode clauses—separating **macro paragraph fluff** from **micro clause friction**:

$$V = C \times E_{\text{eff}}, \qquad E_{\text{eff}} = \left(E_{\text{top}}^{\alpha_s} \cdot \left(P_{\text{skim\_stay}}^{\gamma_{\text{stay}}(s, L)} \cdot P_{\text{decode}}\right)^{1 - \alpha_s}\right)^{\gamma_{\text{cd}}(s)}$$

| Funnel Stage | Measured Signal | Cap & Elasticity | Empirical Anchor |
| :--- | :--- | :--- | :--- |
| **Top Anchor** | Opening 3-line answer | Capped on undefined acronyms or huge charts | [Appendix H](appendix/H-fpattern-causal-readability/) (`0/41` inv) |
| **Skim Stay** | Left anchors & walls | Adaptive power tightens on long docs | [Appendix D](appendix/D-layout-thresholds-120/README.md) (125-char) |
| **Clause Decode** | Jargon & clause flow | `s_syntax + 0.25` hard-caps decoding rate | [Appendix K](appendix/K-orthogonality-syntax-decoupling-v34/README.md) (`r = 0.989`) |
| **Scenario Power** | Ore vs. shell weight | `0.85` analysis, `1.00` SOP, `1.05` chat | [Appendix I](appendix/I-asymmetric-elasticity/README.md) (`0/15` inv) |

- **Zero Double Counting (`v3.4`)**: Macro fluff stays in `r_dry`; `s_syntax` counts only breath-clause traps, cutting cross-module `r` from `+0.947` to **`+0.162`**.

---

## Interactive Textbooks

Open these **three zero-CDN offline HTML manuals** in any browser for complete mathematical proofs, RLHF comparisons, and collinearity audits:

| Manual | Coverage | Audience | Offline HTML |
| :--- | :--- | :--- | :--- |
| **Architecture Guide** | 22 sub-scenarios, CLI flags & test recipes | Users & integrators | [Source](appendix/reports/wordtax_guide.html) · [Download](https://raw.githubusercontent.com/BobbyYue/wordtax/main/appendix/reports/wordtax_guide.html) |
| **Math Principles** | RLHF limits, 11-chapter proofs & calculator | Researchers | [Source](appendix/reports/wordtax_math_principles.html) · [Download](https://raw.githubusercontent.com/BobbyYue/wordtax/main/appendix/reports/wordtax_math_principles.html) |
| **Orthogonality Book** | Covariance, FWL, VIF, `dCor` & KSG-MI audit | Eval engineers | [Source](appendix/reports/wordtax_orthogonality_collinearity_textbook.html) · [Download](https://raw.githubusercontent.com/BobbyYue/wordtax/main/appendix/reports/wordtax_orthogonality_collinearity_textbook.html) |

---

## Scope & Known Limits

Check these four operational boundaries before interpreting scores:

- **External facts need sources**: Static `lite-score` checks internal math closure and quote grounding; it never browses the web to verify external claims.
- **Pass `expert` for specialist RFCs**: Default `peer` penalizes unexplained domain terms; set `--audience expert` for specialist peers.
- **Use `literary` for narrative prose**: Fiction and profiles should use `--profile literary` to exempt inverted-pyramid leads and 125-char limits.
- **Human vs. model sample size**: Cross-model blind runs calibrate curve slopes; direct human blind duels currently span 12 pairs ([Appendix C](appendix/C-expression-weights-and-human-ranking/README.md)).

---

## Repository Map & License

| Path | Agent Loads | Role |
| :--- | :--- | :--- |
| [`SKILL.md`](SKILL.md) / [`config/`](config/) | **Yes (Core)** | 7.5 KB progressive entry & `scoring.json` / `lenses.json` truth |
| [`scripts/`](scripts/) / [`assets/`](assets/) | **Yes (JIT)** | Stdlib scanners, scorer, HTML & lexicons |
| [`references/`](references/) | **Single-file** | [Grading](references/grading.md), [Glossary](references/glossary.md), [Rewrite](references/rewrite-and-feishu.md), [Ablation](references/ablation-and-spotcheck.md) |
| [`examples/`](examples/) / [`appendix/`](appendix/README.md) | **No (0 tokens)** | Sample reports, 11 appendices & 5 books |
| [`tests/`](tests/) / [`evals/`](evals/README.md) | **No (Dev / CI)** | 554 unit tests, DOM checks, [repo gate](tools/check_repository.py) & [Changelog](CHANGELOG.md) |

Original code, scoring models, and docs use the [MIT License](LICENSE); public linguistic tables under `assets/` retain upstream licenses.
