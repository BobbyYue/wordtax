# Changelog

All notable architectural, mathematical, and engineering changes to **WordTax** are documented in this file.

---

## [3.4.0] - 2026-12-29

### Added
- **Clause-Level Sentence Clarity (`E4.s_syntax`) & Decoding Bottleneck Cap**:
  - Decoupled micro clause-level decoding friction (`E4.s_syntax`) from macro paragraph bloat (`content.r_dry`), reducing cross-module correlation from `r = +0.9474` to `r = +0.1619` and bringing all 4-factor log-linear `VIF` below `5.0` (`4.61`).
  - Added rigid decoding bottleneck cap `P_decode = min(P_dec_lin, min(r_term, r_coherence) + 0.15, s_syntax + 0.25)` (`syntax_bottleneck_band = 0.25` in `config/scoring.json`).
  - Added deterministic breath-clause syntax trap prescanner (`_run_modifier_chain_hotspots` in `scripts/v2_lenses.py`) detecting >32-char unbroken breath-clauses, `≥ 3` nested `"的"` modifier chains, double/triple negatives, and spelled-out decision numbers.
  - Added cross-module `C × E4` duplicate span rejection in `scoring.validate_defect_ledger`.
- **Universal Cross-Agent Progressive Disclosure**:
  - Added `_build_jit_contract` to `scripts/grader.py lite-scan`, emitting tailored single-scenario rubrics, active probes, and objective ledger schemas at runtime.
  - Slimmed `SKILL.md` by `-82.4%` (`22.5 KB → 4.4 KB`, `81` lines, `154`-char YAML description) with zero host lock-in across Claude Code, Codex, Cursor, and Antigravity.
  - Extracted dedicated on-demand manuals `references/rewrite-and-feishu.md` and `references/ablation-and-spotcheck.md`.
- **Orthogonality Textbook & Empirical Appendices**:
  - Added `appendix/archive/wordtax_orthogonality_collinearity_textbook.html` and `appendix/K-orthogonality-syntax-decoupling-v34/` (44-doc FWL/VIF/dCor/KSG-MI audit + `N = 8` 2×2 orthogonal double-blind verification).

---

## [3.3.0] - 2026-12-17

### Changed
- **Unified 3-Factor Multiplicative Content Architecture**:
  - Replaced mixed additive/subtractive content penalties with $C = \operatorname{round}(C_{\text{ladder}} \times G_{\text{purity}} \times G_{\text{trust}})$, guaranteeing strict positive gradients ($C \in (0, 100]$) across low-scoring drafts and preserving 1-decimal precision when $V < 10$.
  - Calibrated Signal-to-Noise Ratio purity gate $G_{\text{purity}} = \frac{C_{\text{ladder}}}{C_{\text{ladder}} + 1.5 P_{\text{bloat}}}$ (`λ = 1.5`, `r = 0.9929`, `R² = 0.9848`) and unified continuous super-linear trust decay $G_{\text{trust}} = e^{-0.19(n_{\text{core}} + 1.8 n_{\text{over}})^{1.5}} \cdot 0.15^m$ (`w_over = 1.8`).
  - Validated across 44 external public Chinese & English documents (`21/21` dual-blind consensus agreement; archived in `appendix/J-unified-3factor-v33/`).

---

## [3.2.0] - 2026-12-15

### Added
- **Two-Layer Dynamic Asymmetric Cobb-Douglas Readability**:
  - Introduced length-adaptive skim-retention elasticity $\gamma_{\text{stay}}(s, L)$ on $P_{\text{skim\_stay}}$ while keeping $P_{\text{decode}}$ at rigid `1.0` elasticity to prevent jargon dilution.
  - Introduced top-level scenario elasticity $\gamma_{\text{cd}}(s)$ (`0.85` for analytical decision/comprehension/persuasion so dense substance beats empty formatting; `1.00` for execution SOPs; `1.05` for quick messages).
  - Verified on `N = 20` cross-scenario double-blind benchmark (`r = 0.9747`, `0/15` core ore-vs-shell inversions; `appendix/I-asymmetric-elasticity/`).

---

## [3.1.0] - 2026-12-14

### Added
- **F-Pattern Left-Edge Front-Loading & Causal Serial Readability**:
  - Added deterministic left-edge information front-loading metric `f_left_edge` in `scripts/metrics.py` and opening jargon/visual-overload caps.
  - Upgraded readability aggregation to serial non-compensatory `E_top × (P_skim_stay × P_decode)` (`0/41` inversions on controlled skim-reading benchmark; `appendix/H-fpattern-causal-readability/`).

---

## [3.0.0] - 2026-12-13

### Added
- **Three-Tier Nested Conditional Content Ladder ($C_{\text{ladder}}$)**:
  - Structured content evaluation into Base Coverage ($W_1 r_1$) → Reasoning & Boundaries ($W_2 \tilde{r}_1 r_2$) → Insight & Decision ($W_3 \tilde{r}_1 \tilde{r}_2 r_3$) with 90% excellence plateau saturation (`appendix/G-nested-ladder-v3/`).

---

## [2.3.0 - 2.7.0] - 2026-12-08 to 2026-12-12

### Added
- Probe-first verbatim substring verification (`scripts/v2_probes.py`), counterfactual physical ablation workflow (`ablation-prepare` / `ablation-score`), Strategy-B cognitive ladder rung verification (`B → I → R → D`), 4D objective counting ledgers with single-defect attribution, format-agnostic scannability, deterministic inline/table arithmetic verifiers (`scripts/content_verifiers.py`), and single-file zero-CDN bilingual HTML diagnosis/revision reports (`scripts/report_template.py`).
