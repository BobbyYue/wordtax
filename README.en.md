# WordTax

[简体中文](README.md) · **English**

**Document value grading, Word Tax diagnosis, surgical `Judge → Fix` rewriting, and low-tax authoring skill** for Codex, Claude Code, Cursor, Antigravity, and any `SKILL.md`-compatible AI agent.

Strong substance still fails if busy readers cannot locate the decision in 15 seconds or stall inside dense text walls and hedged clauses. WordTax separates **what the substance is worth (`Content Score`)** from **how much of it the target audience actually absorbs (`Effective Readability`)**:

> **`Final Score = Content Score × Effective Readability`**　|　**`Word Tax = Content Score − Final Score`**

---

## Live Examples

Every report is a **zero-CDN, single-file offline HTML** document—download and open in any browser to inspect the score waterfall, 22-metric audit ledger, and 1-to-1 rewrites ranked by score gain:

| Scenario | What Happened | Score Breakdown (`Final = Content × Readability`) | Draft & Offline HTML Reports |
| :--- | :--- | :--- | :--- |
| **[High Ore, Heavy Shell · Surgical Revision](examples/zh-warehouse-decision/)** | Solid financial & sensitivity analysis buried inside a 600-char comma wall with a buried decision and double negatives; structure-only revision with zero invented facts recovers **`+47 pts`** | Draft: `87` × `45%` → **`39`** (Tax `−48`)<br>Revised: `89` × `97%` → **`86`** (Tax `−3`) | [Draft](examples/zh-warehouse-decision/draft.md) · [Revised](examples/zh-warehouse-decision/revised.md)<br>[Draft HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/zh-warehouse-decision/draft-diagnosis.html) · [Revision Diff HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/zh-warehouse-decision/revision-comparison.html) |
| **[Pretty Shell, Flawed Ore · Anti-Gaming](examples/zh-pretty-slop-trap/)** | Crisp Markdown tables and bold anchors (`92%` readability) hiding a subtraction error, an unverified single-cause overclaim, and empty buzzwords | `1.9` × `92%` → **`1.8`** (1-decimal low-end gradient; `Hold Publication`) | [Sample](examples/zh-pretty-slop-trap/document.md)<br>[Anti-Gaming HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/zh-pretty-slop-trap/diagnosis-report.html) |
| **[English Incident Postmortem (`--lang en`)](examples/en-cache-postmortem/)** | Clear cache-stampede causal proof and telemetry falsification; pinpoints a double-negative bureaucratic hedge (`not unreasonable... to consider`) and missing action deadline | `88` × `94%` → **`82`** (Tax `−6`) | [Postmortem](examples/en-cache-postmortem/document.md)<br>[English Diagnosis HTML](https://raw.githubusercontent.com/BobbyYue/wordtax/main/examples/en-cache-postmortem/diagnosis-report.html) |

---

## 1-Minute Install & Quick Start

WordTax runs on **pure Python 3.9+ standard library** (**zero `pip install` dependencies**).

```bash
mkdir -p ~/.agents/skills
git clone https://github.com/BobbyYue/wordtax.git ~/.agents/skills/wordtax
```

> Using a host-specific skill folder? Clone or symlink into `~/.claude/skills/wordtax`, `~/.codex/skills/wordtax`, or `.cursor/skills/wordtax`.

Ask your agent directly in natural language (report language automatically matches your prompt):

```text
Use wordtax to grade this RFC for engineering peers, generate the offline HTML diagnosis report, and list the top 2 edits with the highest score gain.
```

---

## Common Workflows

| Goal | What to Tell Your Agent | Workflow Triggered |
| :--- | :--- | :--- |
| **Grade & diagnose an existing draft** | "Use `wordtax` to score this proposal for cross-team peers and output an HTML diagnosis report." | **Single-pass Lite**: deterministic layout/math scan → verbatim-quoted probes → Python scoring & ROI ranking |
| **Surgical `Judge → Fix` rewrite & diff** | "Rewrite this draft following the `wordtax` prescriptions without inventing facts, and generate a before/after HTML comparison." | **`Judge → Fix` loop**: enforces `≤ 1.05×` length budget, blocks ungrounded content-score inflation, and checks table/style preservation |
| **Draft low-tax docs from scratch** | "Use `wordtax` standards to turn these experiment notes into an executive decision memo, and self-check before delivering." | **Pre-write guide + post-write gate**: loads [authoring-checklist.md](references/authoring-checklist.md) then verifies via `lite-score` |
| **Counterfactual fluff deletion or blind reader test** | "Run a `wordtax` physical ablation test (or 3-tier blind spot-check) on this long report." | **Isolated subagent blind test**: deletes suspected fluff blocks and tests an isolated blind reader to empirically cap substance scores |

---

## Why WordTax Resists Score Inflation & Gaming

- **LLM Extracts Evidence; Python Owns All Math**: [SKILL.md](SKILL.md) stays under 7.5 KB. `grader.py lite-scan` measures layout geometry, table/inline arithmetic closure, and clause-level syntax traps locally, emitting a single-scenario checklist. The LLM only logs verbatim quotes and objective counts; Python deterministically computes every weight, cap, score, and rewrite ROI simulation.
- **Three-Gate Content Scoring**: Content combines a conditional task ladder, a signal-to-noise purity gate, and continuous factual/overclaim trust decay. Pretty Markdown formatting cannot rescue missing baseline answers, arithmetic errors, or unverified causal claims, while low-scoring drafts retain smooth positive gradients instead of collapsing to zero.
- **Orthogonal Macro Fluff vs. Micro Syntax**: Whole-paragraph fluff is penalized once under content purity, while **Sentence Clarity** counts only breath-clause decoding traps (deeply nested modifiers, double negatives, spelled-out decision numerals) and caps decoding speed directly. Blaming the same text span twice across modules raises a hard validation error.
- **Substring-Verified High Scores**: Claiming high analytical depth requires exact verbatim quotes in the source text for causal mechanism, ruled-out alternatives, and decision reversal conditions; unverified claims are automatically downgraded in code.

---

## References & License

[Skill Entry](SKILL.md) · [Scoring Specification](references/grading.md) · [Glossary](references/glossary.md) · [Authoring Checklist](references/authoring-checklist.md) · [Rewrite & Fidelity Rules](references/rewrite-and-feishu.md) · [Ablation & Blind Spot-Check](references/ablation-and-spotcheck.md) · [Benchmark Protocol](evals/README.md) · [Math Derivations & Empirical Archive](appendix/README.md) · [Changelog](CHANGELOG.md)

Original code, scoring formulas, and documentation are released under the [MIT License](LICENSE). Bundled public linguistic reference tables under `assets/` retain their respective upstream licenses.
