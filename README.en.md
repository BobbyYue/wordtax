# WordTax (v3.4.0)

[简体中文](README.md) · **English**

**Document value grading, Word Tax diagnosis, surgical `Judge → Fix` rewriting, and low-tax authoring skill** for Codex, Claude Code, Cursor, Antigravity, and any `SKILL.md`-compatible AI agent.

Strong substance still fails if busy readers cannot locate the decision in 15 seconds or get bogged down in dense text walls and nested bureaucratic clauses. WordTax separates **what the substance is worth (`Content Score C`)** from **how much of it the target audience actually absorbs (`Effective Readability E_eff`)**, quantifies the value lost to poor delivery (**`Word Tax = C − C × E_eff`**), and ranks concrete 1-to-1 rewrites by counterfactual score gain (`ΔV`).

---

## Live Examples & Interactive Textbooks

Every report and textbook is a **zero-CDN, single-file offline HTML** document—download and open directly in any browser:

- **[`examples/zh-warehouse-decision/`](examples/zh-warehouse-decision/)**: *High Ore, Heavy Shell → Surgical `Judge → Fix` Revision* — Draft scores `V = 39` (`C = 87 × E = 45%`, Word Tax `−48`); structure-only revision with zero invented facts recovers **`+47 pts`** to `V = 86` (`C = 89 × E = 97%`, Word Tax `−3`).
- **[`examples/zh-pretty-slop-trap/`](examples/zh-pretty-slop-trap/)**: *Pretty Shell, Empty/Flawed Ore (Anti-Gaming)* — Crisp Markdown tables and bold anchors (`E = 92%`) hiding a subtraction error, an unverified single-cause overclaim, and empty buzzwords get pierced down to `C = 1.9, V = 1.8` (`Hold Publication`).
- **[`examples/en-cache-postmortem/`](examples/en-cache-postmortem/)**: *English Incident Postmortem (`--lang en`)* — Evaluates a Redis/Postgres cache-stampede postmortem (`C = 88, E = 94%, V = 82`), flagging a double-negative bureaucratic hedge (`"not unreasonable... to consider"`) and missing action-item deadlines.
- **Flagship HTML Textbooks (`appendix/reports/`)**:
  - [`wordtax_guide.html`](appendix/reports/wordtax_guide.html) — Full architectural & CLI user guide.
  - [`wordtax_math_principles.html`](appendix/reports/wordtax_math_principles.html) — Complete mathematical derivations, RLHF/RLVR training critique, interactive calculator, and falsifiable probe design.
  - [`wordtax_orthogonality_collinearity_textbook.html`](appendix/reports/wordtax_orthogonality_collinearity_textbook.html) — Covariance, inner products, FWL partial correlation, VIF, distance correlation (`dCor`), KSG mutual information, and the v3.4.0 orthogonality audit.

---

## 1-Minute Install & Quick Start

WordTax runs on **pure Python 3.9+ standard library** (**zero `pip install` dependencies**).

```bash
mkdir -p ~/.agents/skills
git clone https://github.com/BobbyYue/wordtax.git ~/.agents/skills/wordtax
```

> Using a host-specific skill folder? Clone or symlink into `~/.claude/skills/wordtax`, `~/.codex/skills/wordtax`, or `.cursor/skills/wordtax`.

Then ask your agent in plain English (or Chinese—report language automatically matches your prompt):

```text
Use wordtax to grade this RFC for engineering peers, generate the offline HTML diagnosis report, and list the top 2 edits with the highest score gain.
```

To verify locally from the terminal without an LLM:

```bash
python3 -B scripts/grader.py list-scenarios
python3 -B evals/benchmark.py controls
python3 -B -m unittest discover -s tests -p 'test_*.py'
python3 -B tools/check_repository.py
```

---

## Why WordTax Resists Score Inflation & Gaming

1. **LLM Extracts Evidence; Python Owns All Math**:
   - Progressive disclosure keeps [SKILL.md](SKILL.md) under **7.5 KB (81 lines)**.
   - `grader.py lite-scan` deterministically measures F-pattern layout geometry, table/inline arithmetic closure, and breath-clause syntax hotspots, emitting a tailored single-scenario **`jit_contract`**.
   - The LLM fills verbatim-quoted probes and objective counting ledgers (`assessment.json`); [scripts/scoring.py](scripts/scoring.py) deterministically computes all weights, caps, final scores, and counterfactual `ΔV` rewrite rankings.
2. **Unified 3-Factor Multiplicative Content Formula**:

   $$C = \operatorname{round}\!\left(C_{\text{ladder}} \times G_{\text{purity}} \times G_{\text{trust}}\right)$$

   - **3-Tier Nested Conditional Ladder ($C_{\text{ladder}}$)** blocks insight padding when baseline task coverage fails, while saturating at a 90% excellence plateau.
   - **SNR Purity Gate ($G_{\text{purity}}$)** exempts `≤ 10%` natural transitions and decays macro bloat smoothly ($\lambda = 1.5$).
   - **Continuous Trust Decay ($G_{\text{trust}}$)** unifies factual errors and unverified causal overclaims ($w_{\text{over}} = 1.8$), preserving smooth positive gradients even below 10 points (`21/21` dual-blind pairwise agreement across 44 public documents).
3. **Clause-Level Syntax Decoupling & Dynamic Asymmetric Readability (`v3.4.0`)**:
   - Macro paragraph fluff belongs exclusively to `content.r_dry`; **`Sentence Clarity (E4.s_syntax)`** counts only breath-clause decoding traps (nested modifier chains, double negatives, unscannable spelled-out numerals) and enforces a rigid `s_syntax + 0.25` cap on $P_{\text{decode}}$.
   - Cross-module correlation dropped from `+0.947` to **`+0.162`** (all 4-factor log-linear `VIF < 5.0`, 2×2 orthogonal double-blind `r = 0.9886`).
4. **Verbatim Quote & Single-Attribution Guardrails**:
   - Claiming high cognitive rungs (`Attribution R` / `Decision D`) or `pass` probe verdicts without exact substring quotes in the source text triggers automatic code-level downgrades; blaming the same span across multiple dimensions raises an immediate validation error.

---

## License

Original code, scoring formulas, and documentation are released under the [MIT License](LICENSE). Bundled public linguistic reference tables under `assets/` retain their respective upstream licenses (`UNICODE-LICENSE.txt`, `NGSL-NOTICE.txt`, `CMUDICT-LICENSE.txt`, `NLTK-MODEL-LICENSE.txt`).
