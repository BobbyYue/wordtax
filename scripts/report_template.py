"""WordTax Standard Three-Layer HTML Report Template Engine.

Self-contained, zero external CDN, zero host-only CSS variables (--wt-* scoped),
identical rendering in IDE side pane and external browsers (online or offline),
native zh/en bilingual rendering with adaptive Initial vs Revision tab focus.
"""
import html as html_lib
import json
import re


WT_TEMPLATE_CSS = """
*, *::before, *::after { box-sizing: border-box; }
html, body {
  margin: 0; padding: 0;
  background: #f5f7f8; color: #161e22;
  font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Segoe UI", Roboto, sans-serif;
  font-size: 14px; line-height: 1.6;
  -webkit-font-smoothing: antialiased;
}
.wt-shell {
  /* Unified low-saturation semantic palette (1 color = 1 global meaning, 90% calm neutral surfaces):
     - Content track: Steel Indigo (--wt-content)
     - Expression track: Muted Teal (--wt-expr)
     - Good / Gain / After: Sage Green (--wt-ok)
     - Caution / Medium: Warm Ochre (--wt-warn)
     - Loss / Severe / Error: Terracotta Red (--wt-err) */
  --wt-bg: #f6f7f8; --wt-surface: #ffffff; --wt-soft: #f3f5f7;
  --wt-border: #dde3e7; --wt-border-sub: #eaedf0;
  --wt-ink: #161e22; --wt-ink-2: #2f3b42; --wt-muted: #5d6b73;
  --wt-primary: #1d6b48; --wt-primary-fg: #ffffff; --wt-primary-soft: #f2f9f5;
  --wt-content: #25517a; --wt-content-bg: #f2f6fa; --wt-content-bd: #bfd2e4;
  --wt-expr: #1d6368; --wt-expr-bg: #f1f8f8; --wt-expr-bd: #b7d6d8;
  --wt-ok: #1d6b48; --wt-ok-bg: #f2f9f5; --wt-ok-bd: #b4d6c4;
  --wt-blue: #25517a; --wt-blue-bg: #f2f6fa; --wt-blue-bd: #bfd2e4;
  --wt-warn: #9a5c14; --wt-warn-bg: #fcf7ee; --wt-warn-bd: #e5cca0;
  --wt-err: #b53830; --wt-err-bg: #fcf4f4; --wt-err-bd: #e5bbb8;
  max-width: 1080px; margin: 0 auto; padding: 22px 18px 44px;
  background: var(--wt-bg); color: var(--wt-ink);
}
.wt-stack-lg > * + * { margin-top: 18px; }
.wt-stack-md > * + * { margin-top: 14px; }
.wt-stack-sm > * + * { margin-top: 10px; }
.wt-stack-xs > * + * { margin-top: 6px; }
h1 { margin: 6px 0 0; font-size: 22px; line-height: 1.32; font-weight: 800; color: var(--wt-ink); letter-spacing: -0.01em; }
h2 { margin: 0; font-size: 15px; line-height: 1.4; font-weight: 700; color: var(--wt-ink); }
h3 { margin: 0; font-size: 14px; line-height: 1.4; font-weight: 700; color: var(--wt-ink); }
p { margin: 0; }
code { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 12px; background: var(--wt-soft); padding: 1px 5px; border-radius: 4px; color: var(--wt-ink); }
.wt-mono { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-variant-numeric: tabular-nums; }
.wt-flex-between { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }
.wt-flex-wrap { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.wt-grid-4 { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; }
.wt-grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(310px, 1fr)); gap: 14px; }
.wt-pill {
  display: inline-flex; align-items: center; padding: 2px 9px; border-radius: 999px;
  font-size: 12px; font-weight: 600; border: 1px solid var(--wt-border);
  background: var(--wt-soft); color: var(--wt-ink-2); white-space: normal; line-height: 1.35;
  max-width: 100%; overflow-wrap: anywhere;
}
.wt-pill-ok { border-color: var(--wt-ok-bd); background: var(--wt-ok-bg); color: var(--wt-ok); }
.wt-pill-content { border-color: var(--wt-content-bd); background: var(--wt-content-bg); color: var(--wt-content); }
.wt-pill-expr { border-color: var(--wt-expr-bd); background: var(--wt-expr-bg); color: var(--wt-expr); }
.wt-pill-blue { border-color: var(--wt-content-bd); background: var(--wt-content-bg); color: var(--wt-content); }
.wt-pill-warn { border-color: var(--wt-warn-bd); background: var(--wt-warn-bg); color: var(--wt-warn); }
.wt-pill-err { border-color: var(--wt-err-bd); background: var(--wt-err-bg); color: var(--wt-err); }
.v2-badge { display: inline-flex; align-items: center; margin: 2px 6px 2px 0; padding: 2px 9px; border-radius: 999px; font-size: 12px; font-weight: 600; background: var(--wt-soft); border: 1px solid var(--wt-border); color: var(--wt-ink); }
.wt-card { background: var(--wt-surface); border: 1px solid var(--wt-border); border-radius: 12px; padding: 16px; }
.wt-card-flush { background: var(--wt-surface); border: 1px solid var(--wt-border); border-radius: 12px; overflow: hidden; }
.wt-card-hd { padding: 12px 16px; border-bottom: 1px solid var(--wt-border-sub); display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }
.wt-banner { border-radius: 12px; padding: 15px 17px; border: 1px solid var(--wt-border); border-left: 4px solid var(--wt-content); background: var(--wt-surface); }
.wt-banner-ok { border-left-color: var(--wt-ok); }
.wt-banner-expr { border-left-color: var(--wt-expr); }
.wt-banner-content { border-left-color: var(--wt-content); }
.wt-banner-blue { border-left-color: var(--wt-expr); }
.wt-banner-warn { border-left-color: var(--wt-warn); }
.wt-banner-err { border-left-color: var(--wt-err); }
.wt-kicker { font-size: 11.5px; font-weight: 700; letter-spacing: 0.02em; color: var(--wt-muted); }
.wt-banner-hd { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 6px; }
.wt-banner-title { margin-top: 5px; font-size: 17px; font-weight: 800; color: var(--wt-ink); line-height: 1.4; }
.wt-banner-lead { margin-top: 4px; font-size: 14px; font-weight: 600; color: var(--wt-ink); line-height: 1.5; }
.wt-banner-body { margin-top: 3px; font-size: 12.5px; color: var(--wt-muted); line-height: 1.5; }
.wt-sum-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(310px, 1fr)); gap: 12px; margin-top: 12px; }
.wt-sum-box { background: var(--wt-soft); border: 1px solid var(--wt-border-sub); border-radius: 10px; padding: 12px 13px; }
.wt-sum-hd { font-size: 12px; font-weight: 700; color: var(--wt-ink); margin-bottom: 8px; display: flex; align-items: center; justify-content: space-between; gap: 6px; padding-bottom: 6px; border-bottom: 1px solid var(--wt-border); }
.wt-sum-items { display: flex; flex-direction: column; gap: 8px; }
.wt-sum-item { padding: 9px 11px; border-radius: 8px; background: var(--wt-surface); border: 1px solid var(--wt-border-sub); }
.wt-sum-item-hd { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; font-size: 12.5px; line-height: 1.45; color: var(--wt-ink); }
.wt-sum-idx { display: inline-flex; align-items: center; justify-content: center; width: 18px; height: 18px; border-radius: 999px; background: #334155; color: #fff; font-size: 11px; font-weight: 700; flex-shrink: 0; }
.wt-sum-idx-err { background: #334155; }
.wt-sum-jump { color: var(--wt-ink); font-weight: 700; text-decoration: none; cursor: pointer; }
.wt-sum-jump:hover { color: var(--wt-primary); text-decoration: underline; }
.wt-sum-sub { margin: 4px 0 0; padding-left: 16px; font-size: 12px; color: var(--wt-ink-2); line-height: 1.5; }
.wt-sum-sub li + li { margin-top: 3px; }
.wt-sum-sub-p { margin: 4px 0 0; font-size: 12px; color: var(--wt-ink-2); line-height: 1.5; }
.wt-sum-keep { margin-top: 10px; padding: 9px 12px; border-radius: 8px; background: var(--wt-soft); border: 1px solid var(--wt-border-sub); border-left: 3px solid var(--wt-ok); font-size: 12.5px; color: var(--wt-ink-2); line-height: 1.5; }
.wt-sum-keep-ul { margin: 4px 0 0; padding-left: 17px; font-size: 12px; color: var(--wt-ink-2); line-height: 1.5; }
.wt-sum-keep-ul li + li { margin-top: 3px; }
.wt-details { margin-top: 8px; }
.wt-details summary { cursor: pointer; font-size: 12px; font-weight: 600; color: var(--wt-primary); user-select: none; }
.wt-ldg-line + .wt-ldg-line { margin-top: 3px; padding-top: 3px; border-top: 1px dashed var(--wt-border-sub); color: var(--wt-muted); }
.wt-rx-card.wt-rx-flash { box-shadow: 0 0 0 2px var(--wt-primary); }
.wt-kpi { background: var(--wt-surface); border: 1px solid var(--wt-border); border-radius: 12px; padding: 13px 15px; }
.wt-kpi-tax { border-color: var(--wt-border); background: var(--wt-surface); }
.wt-kpi-tax-ok { border-color: var(--wt-border); background: var(--wt-surface); }
.wt-kpi-label { font-size: 12px; color: var(--wt-muted); font-weight: 600; }
.wt-kpi-row { display: flex; align-items: baseline; gap: 7px; margin-top: 4px; }
.wt-kpi-num { font-size: 28px; font-weight: 800; line-height: 1.15; font-variant-numeric: tabular-nums; color: var(--wt-ink); }
.wt-kpi-sub { margin-top: 5px; font-size: 12px; color: var(--wt-muted); font-variant-numeric: tabular-nums; line-height: 1.45; }
.wt-ok { color: var(--wt-ok); } .wt-content { color: var(--wt-content); } .wt-expr { color: var(--wt-expr); } .wt-blue { color: var(--wt-blue); } .wt-warn { color: var(--wt-warn); } .wt-err { color: var(--wt-err); } .wt-muted { color: var(--wt-muted); } .wt-ink2 { color: var(--wt-ink-2); }
.wt-bold { font-weight: 700; } .wt-xs { font-size: 12px; } .wt-sm { font-size: 13px; }
.wt-tabs {
  position: sticky; top: 0; z-index: 20;
  display: flex; flex-wrap: wrap; gap: 8px;
  padding: 10px 0 11px; margin-top: 12px;
  background: var(--wt-bg); border-bottom: 1px solid var(--wt-border);
}
.wt-tab-btn, .wt-flt-btn {
  appearance: none; border: 1px solid var(--wt-border); background: var(--wt-surface); color: var(--wt-ink);
  border-radius: 8px; padding: 7px 13px; font-size: 12.5px; font-weight: 600; font-family: inherit; cursor: pointer;
  transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}
.wt-flt-btn { padding: 5px 10px; font-size: 12px; font-weight: 500; }
.wt-tab-btn:hover, .wt-flt-btn:hover { border-color: var(--wt-ink); color: var(--wt-ink); }
.wt-tab-btn[aria-selected="true"], .wt-flt-btn[aria-pressed="true"] {
  background: var(--wt-ink); color: #ffffff; border-color: var(--wt-ink);
}
.wt-panel[hidden] { display: none; }
.wt-guardrail {
  display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center;
  padding: 10px 14px; border-radius: 10px; border: 1px solid var(--wt-border); background: var(--wt-surface); font-size: 12.5px; color: var(--wt-ink-2);
}
.wt-rx-toolbar {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px;
  padding: 10px 14px; border-radius: 10px; border: 1px solid var(--wt-border); background: var(--wt-surface);
}
.wt-rx-card {
  background: var(--wt-surface); border: 1px solid var(--wt-border); border-radius: 12px; overflow: hidden;
}
.wt-rx-hd {
  padding: 11px 16px; background: var(--wt-soft); border-bottom: 1px solid var(--wt-border-sub);
  display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; cursor: pointer;
}
.wt-rx-card.wt-collapsed .wt-rx-hd { border-bottom: 0; }
.wt-rx-card.wt-collapsed .wt-rx-body { display: none; }
.wt-rx-hd-main { display: flex; flex-direction: column; gap: 4px; min-width: 0; flex: 1; }
.wt-rx-hd-row { display: flex; flex-wrap: wrap; align-items: center; gap: 7px; }
.wt-rx-title { font-size: 14px; font-weight: 700; color: var(--wt-ink); line-height: 1.4; }
.wt-rx-loc { font-size: 12px; color: var(--wt-muted); line-height: 1.4; }
.wt-rx-hd-right { display: flex; align-items: center; gap: 6px; flex-shrink: 0; }
.wt-rx-chev { font-size: 12px; color: var(--wt-muted); width: 18px; text-align: center; transition: transform 0.15s ease; }
.wt-rx-card.wt-collapsed .wt-rx-chev { transform: rotate(-90deg); }
.wt-rx-body {
  display: flex; flex-direction: column; gap: 10px; padding: 13px 15px 15px;
}
.wt-rx-why-bar {
  display: flex; align-items: baseline; gap: 8px; padding: 8px 12px; border-radius: 8px;
  background: var(--wt-soft); border: 1px solid var(--wt-border-sub); font-size: 12.5px; line-height: 1.55; color: var(--wt-ink-2);
}
.wt-rx-why-tag { font-size: 11.5px; font-weight: 700; color: var(--wt-muted); white-space: nowrap; flex-shrink: 0; }
.wt-rx-why-txt { flex: 1; min-width: 0; }
.wt-rx-pairs { display: flex; flex-direction: column; gap: 8px; }
.wt-rx-pair-hd {
  display: grid; grid-template-columns: 1fr 22px 1fr; gap: 8px; padding: 0 2px;
  font-size: 11.5px; font-weight: 700; letter-spacing: 0.01em;
}
.wt-rx-pair-row {
  display: grid; grid-template-columns: 1fr 22px 1fr; gap: 8px; align-items: stretch;
}
.wt-rx-arrow {
  display: flex; align-items: center; justify-content: center;
  color: #94a3b8; font-size: 14px; font-weight: 700; user-select: none;
}
.wt-rx-cell {
  display: flex; align-items: flex-start; gap: 8px; padding: 10px 12px; border-radius: 8px;
  border: 1px solid var(--wt-border-sub); background: var(--wt-soft); font-size: 13px; line-height: 1.58; color: var(--wt-ink-2);
}
.wt-rx-cell-txt { flex: 1; min-width: 0; }
.wt-rx-cell-txt strong { color: var(--wt-ink); }
.wt-rx-num {
  display: inline-flex; align-items: center; justify-content: center; width: 19px; height: 19px;
  border-radius: 999px; font-size: 11px; font-weight: 700; flex-shrink: 0; margin-top: 1px;
}
.wt-rx-num-err { background: var(--wt-err-bg); color: var(--wt-err); border: 1px solid var(--wt-err-bd); }
.wt-rx-num-ok { background: var(--wt-ok-bg); color: var(--wt-ok); border: 1px solid var(--wt-ok-bd); }
.wt-rx-top {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 10px;
}
.wt-rx-box {
  padding: 10px 13px; border-radius: 8px; border: 1px solid var(--wt-border-sub); background: var(--wt-soft);
  font-size: 13px; line-height: 1.6;
}
.wt-rx-before { background: var(--wt-soft); border-color: var(--wt-border-sub); border-left: 3px solid var(--wt-err); }
.wt-rx-why { background: var(--wt-soft); border-color: var(--wt-border-sub); }
.wt-rx-after { background: #f5fbf8; border-color: var(--wt-ok-bd); border-left: 3px solid var(--wt-ok); }
.wt-rx-lbl { font-size: 11.5px; font-weight: 700; letter-spacing: 0.01em; margin-bottom: 5px; }
.wt-rx-mob-lbl { display: none; font-size: 11px; font-weight: 700; margin-bottom: 4px; }
@media (max-width: 720px) {
  .wt-rx-pair-hd { display: none; }
  .wt-rx-pair-row { grid-template-columns: 1fr; gap: 4px; }
  .wt-rx-arrow { transform: rotate(90deg); height: 18px; }
  .wt-rx-mob-lbl { display: block; }
}
.wt-rx-lead { margin: 0 0 5px; font-weight: 600; color: var(--wt-ink); }
.wt-rx-p { margin: 0; color: var(--wt-ink-2); }
ul.wt-rx-ul, ol.wt-rx-ol { margin: 2px 0 0; padding-left: 18px; color: var(--wt-ink-2); }
ul.wt-rx-ul li + li, ol.wt-rx-ol li + li { margin-top: 4px; }
ul.wt-rx-ul li strong, ol.wt-rx-ol li strong { color: var(--wt-ink); }
.wt-bar-hd { display: flex; justify-content: space-between; gap: 8px; font-size: 12px; margin-bottom: 4px; }
.wt-bar-track { position: relative; height: 8px; border-radius: 999px; background: #e3e8ec; overflow: hidden; }
.wt-bar-fill { height: 100%; border-radius: 999px; background: var(--wt-ok); }
.wt-bar-fill-warn { background: #c97a16; }
.wt-bar-fill-err { background: var(--wt-err); }
.wt-bar-fill-base { background: #64748b; }
.wt-mini-bar { display: inline-flex; align-items: center; gap: 8px; min-width: 110px; }
.wt-mini-track { flex: 1; height: 7px; border-radius: 999px; background: #e3e8ec; overflow: hidden; min-width: 56px; }
.wt-tbl-wrap { width: 100%; overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 12.5px; text-align: left; }
thead th { padding: 9px 12px; font-weight: 700; color: var(--wt-muted); background: var(--wt-soft); border-bottom: 1px solid var(--wt-border); white-space: nowrap; }
tbody td { padding: 10px 12px; vertical-align: top; border-bottom: 1px solid var(--wt-border-sub); color: var(--wt-ink-2); line-height: 1.55; }
tbody tr:last-child td { border-bottom: 0; }
tbody tr:hover td { background: #f8fafb; }
.wt-num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.wt-nowrap { white-space: nowrap; }
.wt-key-sub { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 11px; color: var(--wt-muted); margin-top: 2px; }
.wt-val-pill { display: inline-block; min-width: 48px; text-align: center; padding: 2px 8px; border-radius: 6px; font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 12px; font-weight: 700; font-variant-numeric: tabular-nums; }
.wt-val-ok { background: var(--wt-ok-bg); color: var(--wt-ok); border: 1px solid var(--wt-ok-bd); }
.wt-val-warn { background: var(--wt-warn-bg); color: var(--wt-warn); border: 1px solid var(--wt-warn-bd); }
.wt-val-err { background: var(--wt-err-bg); color: var(--wt-err); border: 1px solid var(--wt-err-bd); }
.wt-fstep {
  padding: 10px 12px; border-radius: 8px; border: 1px solid var(--wt-border-sub); background: var(--wt-soft);
  font-size: 12.5px; line-height: 1.5;
}
.wt-fstep-hd { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; margin-bottom: 5px; }
.wt-fstep-sub { margin-top: 5px; font-size: 11.5px; color: var(--wt-muted); font-variant-numeric: tabular-nums; }
.wt-fstep-hi { border-color: var(--wt-ok-bd); background: var(--wt-ok-bg); color: var(--wt-ink); }
.wt-subbox { padding: 10px 13px; border-radius: 8px; border: 1px solid var(--wt-border-sub); background: var(--wt-soft); }
.wt-subbox-warn { background: var(--wt-warn-bg); border-color: var(--wt-warn-bd); }
.wt-subbox-info { background: var(--wt-expr-bg); border-color: var(--wt-expr-bd); border-left: 3px solid var(--wt-expr); }
.wt-card-content { border-top: 3px solid var(--wt-content); }
.wt-card-expr { border-top: 3px solid var(--wt-expr); }
.wt-legend { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; font-size: 11.5px; color: var(--wt-muted); }
.wt-lg-dot { display: inline-block; width: 8px; height: 8px; border-radius: 999px; margin-right: 4px; vertical-align: middle; }
.wt-ceiling-bar {
  display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 9px 12px; border-radius: 8px;
  background: var(--wt-soft); border: 1px solid var(--wt-border-sub); font-size: 12.5px; color: var(--wt-ink-2);
}
.wt-ceiling-step { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 5px; }
.wt-ceiling-arrow { color: #94a3b8; font-weight: 700; }
.wt-ladder-card {
  padding: 11px 14px; border-radius: 10px; background: var(--wt-card); border: 1px solid var(--wt-border);
  display: flex; flex-direction: column; gap: 8px;
}
.wt-ladder-steps { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.wt-rung {
  display: inline-flex; align-items: center; gap: 5px; padding: 4px 10px; border-radius: 999px;
  font-size: 12px; font-weight: 600; border: 1px solid var(--wt-border); background: var(--wt-soft); color: var(--wt-muted);
}
.wt-rung-done { background: #edf7f2; border-color: var(--wt-ok-bd); color: var(--wt-ok); }
.wt-rung-cur { background: #1e293b; border-color: #1e293b; color: #ffffff; }
.wt-rung-tgt { border-style: dashed; border-color: #25517a; color: #25517a; background: #f0f6fb; }
.wt-spot-card {
  padding: 12px 15px; border-radius: 10px; border: 1px solid var(--wt-border); background: var(--wt-card);
  display: flex; flex-direction: column; gap: 8px;
}
.wt-spot-blocked { border-color: var(--wt-err-bd); border-left: 4px solid var(--wt-err); background: #fff9f9; }
.wt-spot-ok { border-color: var(--wt-ok-bd); border-left: 4px solid var(--wt-ok); background: #f6fcf9; }
.wt-spot-row {
  padding: 8px 10px; border-radius: 7px; border: 1px solid var(--wt-border-sub); background: #ffffff;
  font-size: 12.5px; line-height: 1.55; color: var(--wt-ink-2);
}
.wt-research-note {
  padding: 9px 13px; border-radius: 8px; background: var(--wt-warn-bg);
  border: 1px solid var(--wt-warn-bd); border-left: 3px solid var(--wt-warn);
  font-size: 12.5px; color: var(--wt-ink-2); line-height: 1.55;
}
.wt-lens-item { padding: 11px 13px; border-radius: 8px; border: 1px solid var(--wt-border-sub); background: var(--wt-soft); display: flex; flex-direction: column; gap: 6px; }
ul.wt-list, ol.wt-list { margin: 4px 0 0; padding-left: 18px; font-size: 12.5px; color: var(--wt-ink-2); line-height: 1.58; }
ul.wt-list li + li, ol.wt-list li + li { margin-top: 5px; }
.wt-lg-hatch {
  display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 4px; vertical-align: middle;
  background: repeating-linear-gradient(45deg, #ebe5de 0 2px, #b08968 2px 4px); border: 1px solid #b08968;
}
.wt-svg { display: block; width: 100%; height: auto; background: #ffffff; border-radius: 8px; }
.wt-svg-base { fill: #e6ebf0; } .wt-svg-milestone { fill: #64748b; } .wt-svg-cap { fill: #25517a; }
.wt-svg-rgap { fill: url(#wt-rgap-hatch); stroke: #b08968; stroke-width: 1; }
.wt-svg-loss-hi { fill: #b53830; } .wt-svg-loss-md { fill: #d46b5e; } .wt-svg-loss-lo { fill: #e8bab3; } .wt-svg-gate { fill: #991b1b; }
.wt-svg-v-ok { fill: #1d6b48; } .wt-svg-v-ink { fill: #1e293b; }
.wt-svg-grid { stroke: #e4e9ed; stroke-width: 1; stroke-dasharray: 4,4; }
.wt-svg-drop { stroke: #cdd6dc; stroke-width: 1; stroke-dasharray: 2,2; }
.wt-svg-sep { stroke: #e2e8f0; stroke-width: 1; stroke-dasharray: 3,3; }
.wt-svg-axis { stroke: #94a3b8; stroke-width: 1.2; }
.wt-svg-t { fill: #161e22; font-size: 11.5px; font-weight: 700; font-family: inherit; }
.wt-svg-t-cap { fill: #25517a; font-size: 11.5px; font-weight: 800; font-family: inherit; }
.wt-svg-t-sub { fill: #475569; font-size: 11.5px; font-weight: 600; font-family: inherit; }
.wt-svg-t-lo { fill: #64748b; font-size: 11.5px; font-weight: 500; font-family: inherit; }
.wt-svg-sub { fill: #5d6b73; font-size: 11px; font-family: inherit; }
.wt-svg-rgap-txt { fill: #8c5a32; font-size: 11.5px; font-weight: 700; font-family: inherit; }
.wt-svg-loss-hi-txt { fill: #b53830; font-size: 11.5px; font-weight: 700; font-family: inherit; }
.wt-svg-loss-md-txt { fill: #b5483d; font-size: 11.5px; font-weight: 700; font-family: inherit; }
.wt-svg-loss-lo-txt { fill: #9b645c; font-size: 11.5px; font-weight: 600; font-family: inherit; }
.wt-svg-err { fill: #991b1b; font-size: 11.5px; font-weight: 700; font-family: inherit; }
.wt-svg-ok { fill: #1d6b48; font-size: 11.5px; font-weight: 700; font-family: inherit; }
.wt-svg-ink { fill: #1e293b; font-size: 11.5px; font-weight: 800; font-family: inherit; }
.wt-foot {
  padding-top: 12px; border-top: 1px solid var(--wt-border-sub);
  display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px; font-size: 12px; color: var(--wt-muted);
}
@media print { .wt-tabs, .wt-flt-btn, .wt-rx-toolbar, .wt-rx-chev { display: none; } .wt-panel[hidden] { display: block !important; } .wt-rx-card.wt-collapsed .wt-rx-body { display: flex !important; } }
"""


def _e(v):
    return html_lib.escape(str(v), quote=True)


_CIRCLED_RE = re.compile(r"[①②③④⑤⑥⑦⑧⑨⑩]\s*")


def _fmt_inline_lead(text):
    """Highlight a short leading label before ':' / '：' / '——' for scannability."""
    s = text.strip()
    if not s:
        return ""
    for sep in ("：", ": ", "——", " — "):
        idx = s.find(sep)
        if 2 <= idx <= 26:
            head = s[:idx]
            if "http" not in head and "（" not in head and "(" not in head:
                return f'<strong>{_e(head)}</strong>{_e(sep)}{_e(s[idx + len(sep):])}'
    return _e(s)


def _split_sentences(text):
    """Split dense multi-sentence prose on Chinese/English sentence terminators."""
    parts = [p.strip() for p in re.split(r"(?<=[。！？!?])\s+|(?<=\.)\s+(?=[A-Z0-9])", text) if p.strip()]
    return parts


def _render_scannable_html(val, *, muted=False):
    """Turn dense string or list fields into compact, scannable bullets/steps."""
    p_cls = "wt-xs wt-muted" if muted else "wt-rx-p"
    ul_cls = "wt-list" if muted else "wt-rx-ul"
    ol_cls = "wt-list" if muted else "wt-rx-ol"
    if isinstance(val, (list, tuple)):
        items = [str(x).strip() for x in val if str(x).strip()]
        if not items:
            return ""
        if len(items) == 1:
            return _render_scannable_html(items[0], muted=muted)
        return f'<ul class="{ul_cls}">' + "".join(f'<li>{_fmt_inline_lead(it)}</li>' for it in items) + '</ul>'

    text = str(val or "").strip()
    if not text:
        return ""

    # 1. Explicit circled-number lists (① ... ② ... ③ ...)
    if len(_CIRCLED_RE.findall(text)) >= 2:
        parts = _CIRCLED_RE.split(text)
        lead = parts[0].strip().rstrip("：:")
        items = [p.strip().rstrip("；;") for p in parts[1:] if p.strip()]
        out = f'<p class="wt-rx-lead">{_e(lead)}</p>' if lead else ""
        return out + f'<ol class="{ol_cls}">' + "".join(f'<li>{_fmt_inline_lead(it)}</li>' for it in items) + '</ol>'

    # 2. Explicit multi-line text
    lines = [ln.strip().lstrip("-•* ").strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) >= 2:
        return f'<ul class="{ul_cls}">' + "".join(f'<li>{_fmt_inline_lead(ln)}</li>' for ln in lines) + '</ul>'

    # 3. Semicolon-separated clauses in longer blocks
    sep = "；" if "；" in text else ("; " if "; " in text and len(text) > 75 else None)
    if sep:
        parts = [p.strip().rstrip("；;") for p in text.split(sep) if p.strip()]
        if len(parts) >= 2:
            first = parts[0]
            lead = ""
            if "：" in first and first.index("：") >= 10:
                ci = first.index("：")
                lead = first[:ci].strip()
                parts[0] = first[ci + 1:].strip()
            out = f'<p class="wt-rx-lead">{_e(lead)}</p>' if lead else ""
            return out + f'<ul class="{ul_cls}">' + "".join(f'<li>{_fmt_inline_lead(it)}</li>' for it in parts if it) + '</ul>'

    # 4. Long multi-sentence block (> 85 chars with >= 2 sentences) -> bold lead + bullets
    if len(text) > 85:
        sents = _split_sentences(text)
        if len(sents) >= 2:
            lead = sents[0]
            rest = sents[1:]
            if len(rest) == 1:
                return f'<p class="wt-rx-lead">{_fmt_inline_lead(lead)}</p><p class="{p_cls}">{_fmt_inline_lead(rest[0])}</p>'
            return f'<p class="wt-rx-lead">{_fmt_inline_lead(lead)}</p><ul class="{ul_cls}">' + "".join(f'<li>{_fmt_inline_lead(s)}</li>' for s in rest) + '</ul>'

    return f'<p class="{p_cls}">{_fmt_inline_lead(text)}</p>'


def _fmt_ledger_note(text):
    """Format a 23-metric ledger note into 1-2 scannable lines (split on ';' / '；')."""
    s = str(text or "").strip()
    if not s:
        return ""
    sep = "；" if "；" in s else ("; " if "; " in s and len(s) > 70 else None)
    if sep:
        parts = [p.strip().rstrip("；;") for p in s.split(sep) if p.strip()]
        if len(parts) >= 2:
            return "".join(f'<div class="wt-ldg-line">{_fmt_inline_lead(p)}</div>' for p in parts[:3])
    return f'<div class="wt-ldg-line">{_fmt_inline_lead(s)}</div>'


def _scenario_caps(scores):
    """Extract active scenario content weights & module caps (defaults to decision 28/16/28/28)."""
    cw = scores.get("content_weights") or {
        "cov_req": 16.0, "r_claim": 8.0, "s_insight": 4.0,
        "C_lean": 16.0,
        "r_numeric": 18.0, "r_boundary": 10.0,
        "s_judgment": 18.0, "s_action": 10.0,
    }
    res_max = float(scores.get("C_research_max", cw["cov_req"] + cw["r_claim"] + cw["s_insight"]))
    lean_max = float(scores.get("C_lean_max", cw.get("C_lean", 16.0)))
    rig_max = float(scores.get("C_rigor_max", cw["r_numeric"] + cw["r_boundary"]))
    dec_max = float(scores.get("C_decision_max", cw["s_judgment"] + cw["s_action"]))
    return cw, res_max, lean_max, rig_max, dec_max


def _compute_content_leaks(value_model, lang="zh"):
    """Decompose Content shortfall into Stage 0 (Research Value Gap -> Rewrite Cap) and Stage 1 (Editable Content Gaps -> C)."""
    s = value_model["scores"]
    is_en = (lang == "en")
    _, res_max, lean_max, rig_max, dec_max = _scenario_caps(s)
    c_val = float(s["C"])
    c_res = float(s.get("C_research", res_max))
    res_gap = round(max(0.0, res_max - c_res), 1)
    rw_cap = float(s.get("rewrite_cap", round(max(c_val, 100.0 - res_gap))))
    # Keep exact closure: 100 - res_gap_exact = rw_cap
    res_gap_exact = round(max(0.0, 100.0 - rw_cap), 1)

    edit_gap = max(0.0, round(rw_cap - c_val, 1))
    ceilings = value_model.get("ceilings") or {}
    deriv_gap = float(ceilings.get("derivation_editable_gap") or 0.0) if ceilings.get("gap_mode") == "split" else 0.0
    c_lad_wf = float(s.get("C_ladder", c_val))
    g_bloat = round(max(0.0, c_lad_wf * (1.0 - float(s.get("G_purity", 1.0)))), 1) if "G_purity" in s else max(0.0, float(s.get("P_bloat", 0.0)))
    g_gate = max(0.0, float(s.get("accuracy_cap_loss", 0.0)))
    g_over = max(0.0, float(s.get("overclaim_cap_loss", 0.0)))
    g_drag = max(0.0, float(s.get("nesting_drag", 0.0)))
    if s.get("content_model") == "nested_ladder_v3" or "C_facts_max" in s:
        wf = float(s.get("C_facts_max", 0.0))
        wr = float(s.get("C_reasoning_max", 0.0))
        wa = float(s.get("C_action_max", 0.0))
        g_t1 = max(0.0, wf - float(s.get("C_facts", wf)))
        g_t2 = max(0.0, wr - float(s.get("C_reasoning", wr)))
        g_t3 = max(0.0, wa - float(s.get("C_action", wa)))
        raw_edit = [
            ("cgap", "Existing-Data Derivation Gap" if is_en else "已有数据补推理缺口", deriv_gap),
            ("cgap", "Tier 1: Facts Gap" if is_en else "事实层缺口", g_t1),
            ("cgap", "Tier 2: Mechanism Gap" if is_en else "机制层缺口", g_t2),
            ("cgap", "Tier 3: Action Gap" if is_en else "行动层缺口", g_t3),
            ("cgap", "Lower-Tier Nesting Drag" if is_en else "下层传导折损", g_drag),
            ("cgap", "SNR Purity Dilution (Fluff)" if is_en else "信噪比纯度稀释（注水）", g_bloat),
            ("gate", "Overclaim Trust Decay" if is_en else "结论越界可信度衰减", g_over),
            ("gate", "Core Flaw Trust Decay" if is_en else "核心硬伤可信度衰减", g_gate),
        ]
    else:
        g_lean = max(0.0, lean_max - float(s.get("C_lean", lean_max)))
        g_rig = max(0.0, rig_max - float(s.get("C_rigor", rig_max)))
        g_dec = max(0.0, dec_max - float(s.get("C_decision", dec_max)))
        raw_edit = [
            ("cgap", "Existing-Data Derivation Gap" if is_en else "已有数据补推理缺口", deriv_gap),
            ("cgap", "Conciseness Gap" if is_en else "凝练缺口", g_lean),
            ("cgap", "Rigor & Bounds Gap" if is_en else "严谨缺口", g_rig),
            ("cgap", "Decision Gap" if is_en else "决策缺口", g_dec),
            ("cgap", "Fluff Penalty" if is_en else "注水扣分", g_bloat),
            ("gate", "Accuracy Cap Lock" if is_en else "硬伤封顶锁扣", g_gate),
        ]
    out = []
    if res_gap_exact > 0:
        out.append(("rgap", "Research Value Gap" if is_en else "研究价值缺口（需补研究）", res_gap_exact))
    if edit_gap > 0:
        active = [(k, lbl, val) for k, lbl, val in raw_edit if val > 0.05]
        total_raw = sum(v for _, _, v in active)
        if total_raw <= 0:
            out.append(("cgap", "Editable Content Gap" if is_en else "可改内容缺口", edit_gap))
        else:
            allocated = 0.0
            edit_out = []
            for idx, (k, lbl, val) in enumerate(active):
                if idx == len(active) - 1:
                    pts = max(0.0, round(edit_gap - allocated, 1))
                else:
                    pts = round(edit_gap * (val / total_raw), 1)
                    allocated += pts
                if pts > 0:
                    edit_out.append((k, lbl, pts))
            diff = round(edit_gap - sum(p for _, _, p in edit_out), 1)
            if abs(diff) >= 0.05 and edit_out:
                max_i = max(range(len(edit_out)), key=lambda i: edit_out[i][2])
                k, lbl, p = edit_out[max_i]
                edit_out[max_i] = (k, lbl, round(max(0.1, p + diff), 1))
            out.extend(edit_out)
    return out


def _compute_waterfall_leaks(value_model, lang="zh"):
    """Decompose Word Tax across Entry / Structure / Layout / Wording shortfalls."""
    s = value_model["scores"]
    w = value_model["profile_weights"]
    is_en = (lang == "en")
    tax = max(0.0, float(s["C"]) - float(s["V"]))
    gaps = [
        ("Entry" if is_en else "入口税", max(0.0, w["E1"] * 100.0 - s["E1"])),
        ("Structure" if is_en else "结构税", max(0.0, w["E2"] * 100.0 - s["E2"])),
        ("Layout" if is_en else "版面税", max(0.0, w["E3"] * 100.0 - s["E3"])),
        ("Wording" if is_en else "文字税", max(0.0, w["E4"] * 100.0 - s["E4"])),
    ]
    total_gap = sum(g for _, g in gaps)
    leaks = []
    if tax > 0 and total_gap > 0:
        allocated = 0.0
        for idx, (lbl, g) in enumerate(gaps):
            if idx == len(gaps) - 1:
                pts = max(0.0, round(tax - allocated, 1))
            else:
                pts = round(tax * (g / total_gap), 1)
                allocated += pts
            if pts > 0:
                leaks.append((lbl, pts))
    elif tax > 0:
        leaks.append(("Word Tax" if is_en else "综合表达税", round(tax, 1)))
    return leaks


def _build_waterfall_svg(value_model, lang="zh"):
    """Build an inline SVG waterfall: 100 -> Research Gap -> Rewrite Ceiling -> Editable Content -> Content Score -> Word Tax -> Final Score."""
    s = value_model["scores"]
    is_en = (lang == "en")
    _, res_max, _, _, _ = _scenario_caps(s)
    c_val = float(s["C"])
    v_val = float(s["V"])
    rw_cap = float(s.get("rewrite_cap", round(max(c_val, (100.0 - res_max) + float(s.get("C_research", res_max))))))
    c_leaks = _compute_content_leaks(value_model, lang=lang)
    r_leaks = [x for x in c_leaks if x[0] == "rgap"]
    e_c_leaks = [x for x in c_leaks if x[0] != "rgap"]
    t_leaks = _compute_waterfall_leaks(value_model, lang=lang)

    # Horizontal bar waterfall: X spans [194, 714] for 0..100 scale (5.2 px per point)
    x0 = 194.0
    scale = 5.2
    rows = []
    sep_indices = []
    rows.append(("base", "Theoretical Ceiling" if is_en else "理论上限（零损耗）", 0.0, 100.0, "100"))
    cursor = 100.0
    for kind_k, lbl, pts in r_leaks:
        nxt = max(rw_cap, round(cursor - pts, 2))
        rows.append((kind_k, (f"- {lbl}" if is_en else f"− {lbl}"), nxt, cursor - nxt, f"-{pts:g}" if is_en else f"−{pts:g}"))
        cursor = nxt
    sep_indices.append(len(rows))
    rows.append(("cap", "Rewrite Ceiling (No Research)" if is_en else "当前改稿上限（不动研究）", 0.0, rw_cap, f"{int(rw_cap)}"))
    cursor = rw_cap
    for kind_k, lbl, pts in e_c_leaks:
        nxt = max(c_val, round(cursor - pts, 2))
        rows.append((kind_k, (f"- {lbl}" if is_en else f"− {lbl}"), nxt, cursor - nxt, f"-{pts:g}" if is_en else f"−{pts:g}"))
        cursor = nxt
    sep_indices.append(len(rows))
    rows.append(("content", "Content Score (Pre-tax)" if is_en else "内容分（税前小计）", 0.0, c_val, f"{int(c_val)}"))
    cursor = c_val
    for lbl, pts in t_leaks:
        nxt = max(v_val, round(cursor - pts, 2))
        rows.append(("tax", (f"- {lbl} Tax" if is_en else f"− 扣{lbl}"), nxt, cursor - nxt, f"-{pts:g}" if is_en else f"−{pts:g}"))
        cursor = nxt
    rows.append(("final", "Final Score" if is_en else "实际得分", 0.0, v_val, f"{int(v_val)} / 100"))

    row_h = 27
    top_pad = 12
    height = top_pad + len(rows) * row_h + 26
    svg = [
        f'<svg viewBox="0 0 800 {height}" class="wt-svg" role="img" aria-label="{"Full Score Waterfall from 100 to Final Score" if is_en else "100 分到实际得分全链路失分瀑布图"}">'
        '<defs><pattern id="wt-rgap-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        '<rect width="6" height="6" fill="#ebe5de"/><line x1="0" y1="0" x2="0" y2="6" stroke="#b08968" stroke-width="2.2"/>'
        '</pattern></defs>'
    ]
    # Grid lines 0, 25, 50, 75, 100
    svg.append('<g class="wt-svg-grid">')
    for tick in (0, 25, 50, 75, 100):
        tx = x0 + tick * scale
        svg.append(f'<line x1="{tx:.1f}" y1="8" x2="{tx:.1f}" y2="{height - 22}"/>')
    svg.append('</g>')
    svg.append(f'<line x1="{x0:.1f}" y1="{height - 22}" x2="{x0 + 100 * scale:.1f}" y2="{height - 22}" class="wt-svg-axis"/>')

    # Subtle horizontal separators above Rewrite Ceiling & Content Score milestones
    for s_idx in sep_indices:
        sep_y = top_pad + s_idx * row_h - 2
        svg.append(f'<line x1="12" y1="{sep_y}" x2="788" y2="{sep_y}" class="wt-svg-sep"/>')

    # Subtle vertical drop connectors linking each waterfall step
    for i in range(len(rows) - 1):
        kind_cur, _, start_cur, span_cur, _ = rows[i]
        drop_val = (start_cur + span_cur) if kind_cur in ("base", "cap", "content") else start_cur
        dx = x0 + drop_val * scale
        y1 = top_pad + i * row_h + 20
        y2 = top_pad + (i + 1) * row_h + 3
        svg.append(f'<line x1="{dx:.1f}" y1="{y1}" x2="{dx:.1f}" y2="{y2}" class="wt-svg-drop"/>')

    for i, (kind, label, start_v, span_v, val_txt) in enumerate(rows):
        y = top_pad + i * row_h
        bx = x0 + start_v * scale
        bw = max(3.0, span_v * scale) if span_v > 0 else 2.0
        if kind == "base":
            cls, lbl_cls, tcls = "wt-svg-base", "wt-svg-t-sub", "wt-svg-sub"
        elif kind == "rgap":
            cls, lbl_cls, tcls = "wt-svg-rgap", "wt-svg-rgap-txt", "wt-svg-rgap-txt"
        elif kind == "cap":
            cls, lbl_cls, tcls = "wt-svg-cap", "wt-svg-t-cap", "wt-svg-t-cap"
        elif kind == "content":
            cls, lbl_cls, tcls = "wt-svg-milestone", "wt-svg-t", "wt-svg-t-sub"
        elif kind == "gate":
            cls, lbl_cls, tcls = "wt-svg-gate", "wt-svg-t", "wt-svg-err"
        elif kind in ("cgap", "tax"):
            if span_v >= 7.0:
                cls, lbl_cls, tcls = "wt-svg-loss-hi", "wt-svg-t", "wt-svg-loss-hi-txt"
            elif span_v >= 4.0:
                cls, lbl_cls, tcls = "wt-svg-loss-md", "wt-svg-t-sub", "wt-svg-loss-md-txt"
            else:
                cls, lbl_cls, tcls = "wt-svg-loss-lo", "wt-svg-t-lo", "wt-svg-loss-lo-txt"
        else:
            is_high_final = v_val >= 85
            cls = "wt-svg-v-ok" if is_high_final else "wt-svg-v-ink"
            lbl_cls = "wt-svg-t"
            tcls = "wt-svg-ok" if is_high_final else "wt-svg-ink"
        svg.append(f'<text x="12" y="{y + 15}" class="{lbl_cls}">{_e(label)}</text>')
        svg.append(f'<rect x="{bx:.1f}" y="{y + 3}" width="{bw:.1f}" height="17" rx="3.5" class="{cls}"/>')
        svg.append(f'<text x="{bx + bw + 8:.1f}" y="{y + 15}" class="{tcls}">{_e(val_txt)}</text>')

    svg.append('<g class="wt-svg-sub" text-anchor="middle">')
    for tick in (0, 25, 50, 75, 100):
        tx = x0 + tick * scale
        svg.append(f'<text x="{tx:.1f}" y="{height - 6}">{tick}</text>')
    svg.append('</g></svg>')
    return "".join(svg)


def _waterfall_takeaway(value_model, lang="zh"):
    """Build a crisp 1-line summary: 100 -> Research Gap -> Rewrite Cap -> Editable Content -> Word Tax -> Final."""
    s = value_model["scores"]
    is_en = (lang == "en")
    _, res_max, _, _, _ = _scenario_caps(s)
    rw_cap = int(s.get("rewrite_cap", round(max(s["C"], (100.0 - res_max) + float(s.get("C_research", res_max))))))
    r_gap = round(max(0.0, 100.0 - rw_cap), 1)
    ed_gap = max(0, rw_cap - int(s["C"]))
    if is_en:
        return f'100 -> Research -{r_gap:g} -> Rewrite Cap {rw_cap} -> Content Edit -{ed_gap} -> Word Tax -{s["tax"]} -> Final {s["V"]}'
    return f'100 → 研究缺口 −{r_gap:g} → 改稿上限 {rw_cap} → 可改内容 −{ed_gap} → 表达税 −{s["tax"]} → 到手 {s["V"]}'


def _metric_health(key, raw_num):
    """Classify a factor's health as ok / warn / err for visual highlighting."""
    v = float(raw_num)
    if key == "r_wall":
        return "ok" if v <= 0.05 else "warn" if v <= 0.15 else "err"
    if key == "truth_gate":
        return "ok" if v >= 0.99 else "warn" if v >= 0.70 else "err"
    if key in ("s_judgment", "s_action", "s_insight"):
        return "ok" if v >= 8.0 else "warn" if v >= 6.0 else "err"
    return "ok" if v >= 0.80 else "warn" if v >= 0.60 else "err"


def _bar_fill_cls(pct):
    if pct >= 80:
        return "wt-bar-fill"
    if pct >= 60:
        return "wt-bar-fill wt-bar-fill-warn"
    return "wt-bar-fill wt-bar-fill-err"


def _metric_rows_data(value_model, scan, lang="zh"):
    """Build all 23 underlying factor entries with honest 3-tier source tags."""
    is_en = (lang == "en")
    c = value_model["inputs"]["content"]
    r = value_model["inputs"]["readability"]
    notes = value_model.get("metric_notes") or {}
    d = (scan or {}).get("density") or {}

    def n(key, default_zh, default_en):
        if key in notes and str(notes[key]).strip():
            return str(notes[key]).strip()
        return default_en if is_en else default_zh

    wall_pct = f"{round((scan or {}).get('r_wall', r['E3']['r_wall']) * 100, 2)}%"
    bold_pct = f"{round((scan or {}).get('rho_bold', 0.0) * 100, 2)}%"
    defs_cnt = (scan or {}).get("defensive_hit_count", 0)
    pre_h1 = d.get("first_screen_chars", d.get("pre_h1_chars", 0))
    tbl_avg = d.get("table_cell_avg_chars", 0)
    max_unbroken = d.get("max_unbroken_text_chars", 0)

    cw, res_max, lean_max, rig_max, dec_max = _scenario_caps(value_model["scores"])
    rm, lm, gm, dm = round(res_max, 1), round(lean_max, 1), round(rig_max, 1), round(dec_max, 1)
    item_status = value_model.get("item_status") or value_model["scores"].get("item_status") or {}
    cond_decs = value_model.get("conditional_decisions") or {}

    def _is_na(k):
        return item_status.get(k) == "not_applicable" or float(cw.get(k, 1.0)) <= 0.0

    def _c_row(grp_en, grp_zh, nm_en, nm_zh, key, active_spec_en, active_spec_zh, fmt_10, src_type, note_zh, note_en):
        grp = grp_en if is_en else grp_zh
        nm = nm_en if is_en else nm_zh
        if _is_na(key):
            na_spec = "N/A for this scenario (0 pts · weight redistributed)" if is_en else "本场景不考核（不计分 · 权重已归并至适用项）"
            c_reason = (cond_decs.get(key) or {}).get("reason")
            na_note = c_reason or ("Disabled by scenario scorecard to avoid bogus penalties or courtesy scores." if is_en else "场景专属评分卡已关闭该项，不亮红灯、不进改稿榜，避免无意义扣分或情面分。")
            return ("C", grp, nm, key, na_spec, "N/A" if is_en else "不适用", None, "na", na_note)
        raw_v = float(0.0 if c.get(key) is None else c[key])
        val_s = f"{raw_v:.1f}" if fmt_10 else f"{raw_v:.2f}"
        return ("C", grp, nm, key, active_spec_en if is_en else active_spec_zh, val_s, raw_v, src_type, n(key, note_zh, note_en))

    sc_now = value_model["scores"]
    wf_m = round(float(sc_now.get("C_facts_max", rm)), 1)
    wr_m = round(float(sc_now.get("C_reasoning_max", gm)), 1)
    wa_m = round(float(sc_now.get("C_action_max", dm)), 1)
    scen_l = str(sc_now.get("scenario") or "decision")
    bnd_grp_en = "Tier 3 · Action" if scen_l == "execution" else "Tier 2 · Mechanism"
    bnd_grp_zh = "第3阶·行动层" if scen_l == "execution" else "第2阶·机制层"
    bnd_den = wa_m if scen_l == "execution" else wr_m

    specs = [
        _c_row("Tier 1 · Facts", "第1阶·事实层", "Answer Coverage", "必答覆盖率", "cov_req",
               f"[0,1] · {cw['cov_req']:g}/{wf_m:g} pts of Tier 1 Facts", f"[0,1] · 占第 1 阶事实层 {cw['cov_req']:g}/{wf_m:g} 分", False, "semantic",
               "对照核心必答问题清单评定实质覆盖比例。", "Substantive coverage of required reader questions."),
        _c_row("Tier 1 · Facts", "第1阶·事实层", "Source Backing", "出处支持率", "r_claim",
               f"[0,1] · {cw['r_claim']:g}/{wf_m:g} pts of Tier 1 Facts (incl. traceability)", f"[0,1] · 占第 1 阶事实层 {cw['r_claim']:g}/{wf_m:g} 分（统一含来源可溯）", False, "semantic",
               "外部关键事实主张绑定可读来源、链接与口径归属的程度（原出处可溯已合并至此，消除重复扣分）。", "Share of key factual claims backed by verifiable, traceable sources (merged with Source Traceability to eliminate double-counting)."),
        _c_row("Tier 1 · Facts", "第1阶·事实层", "Number Accuracy", "数字闭合率", "r_numeric",
               f"[0,1] · {cw['r_numeric']:g}/{wf_m:g} pts of Tier 1 Facts", f"[0,1] · 占第 1 阶事实层 {cw['r_numeric']:g}/{wf_m:g} 分", False, "semantic",
               "正文、表格与图表数字口径对齐及算术闭合程度。", "Arithmetic closure and unit/baseline alignment across text and visuals."),
        _c_row("Tier 2 · Mechanism", "第2阶·机制层", "Mechanism / Insight Depth", "机制与启发深度", "s_insight",
               f"[0,10] · x{cw['s_insight']/10:g} ({cw['s_insight']:g}/{wr_m:g} pts of Tier 2 Mechanism)", f"[0,10] · ×{cw['s_insight']/10:g}（占第 2 阶机制层 {cw['s_insight']:g}/{wr_m:g} 分）", True, "semantic",
               "基于“是不是正确的废话？”评定因果拆解、机制深度与超越常识的增量认知。", "Causal mechanism depth and non-obvious insight beyond generic platitudes."),
        _c_row(bnd_grp_en, bnd_grp_zh, "Boundary Honesty", "边界诚实度", "r_boundary",
               f"[0,1] · {cw['r_boundary']:g}/{bnd_den:g} pts of {bnd_grp_en}", f"[0,1] · 占{bnd_grp_zh} {cw['r_boundary']:g}/{bnd_den:g} 分", False, "semantic",
               "适用门槛、前提条件、局限与反例交代诚实度。", "Honest disclosure of thresholds, limits, and counterexamples."),
        _c_row("Tier 3 · Action", "第3阶·行动层", "Judgment Clarity", "判断清晰度", "s_judgment",
               f"[0,10] · x{cw['s_judgment']/10:g} ({cw['s_judgment']:g}/{wa_m:g} pts of Tier 3 Action)", f"[0,10] · ×{cw['s_judgment']/10:g}（占第 3 阶行动层 {cw['s_judgment']:g}/{wa_m:g} 分）", True, "semantic",
               "是否给出明确结论、取舍与改判条件，不和稀泥。", "Clear recommendations, trade-offs, and reversal criteria instead of vague hedging."),
        _c_row("Tier 3 · Action", "第3阶·行动层", "Actionability", "可执行性", "s_action",
               f"[0,10] · x{cw['s_action']/10:g} ({cw['s_action']:g}/{wa_m:g} pts of Tier 3 Action)", f"[0,10] · ×{cw['s_action']/10:g}（占第 3 阶行动层 {cw['s_action']:g}/{wa_m:g} 分）", True, "hybrid",
               "结合无主被动句检查与“读者卡在哪一步”探针核查行动断点。", "Checked via unattributed passive scan and Action Gap probe."),
        ("C", "Purity Gate" if is_en else "横切·纯度闸门", "Substance Ratio" if is_en else "干货占比", "r_dry",
         "[0,1] · Cross-cutting Purity Gate (<=10% fluff free, 35% -16 pts, max -41)" if is_en else "[0,1] · 横切纯度闸门（注水 ≤10% 免罚，35% 扣 16 分，上限 −41）", f"{c['r_dry']:.2f}", c["r_dry"], "semantic",
         n("r_dry", "基于“删掉会怎样？”估算去掉注水后的有效内容占比。", "Estimated share of non-fluff value via the delete-impact probe.")),
        ("C", "Accuracy Gate" if is_en else "横切·真伪闸门", "Accuracy Cap" if is_en else "核心硬伤封顶", "truth_gate",
         "Core-only 5-step decay (100/83/58/37/22/0; fabricated=0)" if is_en else "仅计核心硬伤 5 步比例加速（100/83/58/37/22/0 · 伪造归零）",
         f"≤{c.get('accuracy_cap', round(c['truth_gate']*100))}", c["truth_gate"], "semantic",
         c["truth_gate_reason"]),

        ("E1", "Entry" if is_en else "表达·入口", "Lead Clarity" if is_en else "开头结论", "lead_hit",
         "[0,1] · 40% of Entry" if is_en else "[0,1] · 占入口 40%", f"{r['E1']['lead_hit']:.2f}", r["E1"]["lead_hit"],
         "hybrid" if (r.get("ledger_audit") or {}).get("notes", {}).get("lead_hit") else "semantic",
         (r.get("ledger_audit") or {}).get("notes", {}).get("lead_hit") or n("lead_hit", f"首段 {(scan or {}).get('lead_chars', 0)} 字；核查开篇是否快速交代核心结论。", f"Lead length {(scan or {}).get('lead_chars', 0)} chars; assesses upfront conclusion clarity.")),
        ("E1", "Entry" if is_en else "表达·入口", "Structure Preview" if is_en else "结构导览", "roadmap_preview",
         "[0,1] · 32% of Entry" if is_en else "[0,1] · 占入口 32%", f"{r['E1']['roadmap_preview']:.2f}", r["E1"]["roadmap_preview"],
         "hybrid" if (r.get("ledger_audit") or {}).get("notes", {}).get("roadmap_preview") else "semantic",
         (r.get("ledger_audit") or {}).get("notes", {}).get("roadmap_preview") or n("roadmap_preview", "开篇是否预告全文板块顺序与跳读入口。", "Whether opening previews sections and jump paths for busy readers.")),
        ("E1", "Entry" if is_en else "表达·入口", "Heading Navigation" if is_en else "目录跳读", "heading_nav",
         "[0,1] · 28% of Entry" if is_en else "[0,1] · 占入口 28%", f"{r['E1']['heading_nav']:.2f}", r["E1"]["heading_nav"], "hybrid",
         (r.get("ledger_audit") or {}).get("notes", {}).get("heading_nav") or n("heading_nav", f"脚本统计 H1={(scan or {}).get('headings', {}).get('h1_count', 0)}, H2={(scan or {}).get('headings', {}).get('h2_count', 0)}；核查目录跳读性。", f"Scanned H1={(scan or {}).get('headings', {}).get('h1_count', 0)}, H2={(scan or {}).get('headings', {}).get('h2_count', 0)}; evaluates heading hierarchy.")),

        ("E2", "Structure" if is_en else "表达·结构", "Format Consistency" if is_en else "格式统一", "r_uniform",
         "[0,1] · 40% of Structure" if is_en else "[0,1] · 占结构 40%", f"{r['E2']['r_uniform']:.2f}", r["E2"]["r_uniform"], "hybrid",
         (r.get("ledger_audit") or {}).get("notes", {}).get("r_uniform") or n("r_uniform", "结合并列子标签扫描与章节/表格/步骤格式统一核验。", "Parallel sub-label scan plus cross-section format uniformity.")),
        ("E2", "Structure" if is_en else "表达·结构", "Logical Flow" if is_en else "逻辑连贯", "r_coherence",
         "[0,1] · 40% of Structure" if is_en else "[0,1] · 占结构 40%", f"{r['E2']['r_coherence']:.2f}", r["E2"]["r_coherence"],
         "hybrid" if (r.get("ledger_audit") or {}).get("notes", {}).get("r_coherence") else "semantic",
         (r.get("ledger_audit") or {}).get("notes", {}).get("r_coherence") or n("r_coherence", "推进顺序、因果衔接、前后自洽与指代清晰（跨章重复统一归干货占比，不在此重复扣分）。", "Progression order, causal links, consistency, and clear references (cross-section repetition is scored solely in Substance Ratio).")),
        ("E2", "Structure" if is_en else "表达·结构", "Section Focus" if is_en else "一节一事", "r_one_job",
         "[0,1] · 20% of Structure" if is_en else "[0,1] · 占结构 20%", f"{r['E2']['r_one_job']:.2f}", r["E2"]["r_one_job"],
         "hybrid" if (r.get("ledger_audit") or {}).get("notes", {}).get("r_one_job") else "semantic",
         (r.get("ledger_audit") or {}).get("notes", {}).get("r_one_job") or n("r_one_job", "每节是否聚焦单一主题，避免单章塞入过多不相关话题。", "Each section focuses on one clear job without overloading.")),

        ("E3", "Layout" if is_en else "表达·版面", "Text Wall Rate" if is_en else "文字墙率", "r_wall",
         "[0,1] · (1-r_wall) x 36% of Layout" if is_en else "[0,1] · 以 (1−文字墙率) 占版面 36%", f"{r['E3']['r_wall']:.2f}", r["E3"]["r_wall"], "auto",
         n("r_wall", f"脚本去噪实测文字墙率 {wall_pct}（越低越好，0% 满分）。", f"Automated denoised scan: Text Wall Rate {wall_pct} (lower is better; 0% = full score).")),
        ("E3", "Layout" if is_en else "表达·版面", "Visual Anchors" if is_en else "视觉锚点", "s_anchor",
         "[0,1] · 24% of Layout" if is_en else "[0,1] · 占版面 24%", f"{r['E3']['s_anchor']:.2f}", r["E3"]["s_anchor"], "auto",
         n("s_anchor", f"脚本实测加粗密度 {bold_pct}（健康区间 5%–28%）。", f"Automated scan: bold density {bold_pct} (healthy band 5%–28%).")),
        ("E3", "Layout" if is_en else "表达·版面", "Layout Density" if is_en else "版面密度", "s_layout",
         "[0,1] · 24% of Layout" if is_en else "[0,1] · 占版面 24%", f"{r['E3']['s_layout']:.2f}", r["E3"]["s_layout"], "hybrid",
         (r.get("ledger_audit") or {}).get("notes", {}).get("s_layout") or n("s_layout", f"脚本实测首屏 {pre_h1} 字、表格均格 {tbl_avg} 字、最长连续纯文本 {max_unbroken:,} 字；核查呼吸感与视觉换气节奏。", f"Scanned first screen {pre_h1} chars, avg table cell {tbl_avg} chars, max unbroken text run {max_unbroken:,} chars; evaluates visual pacing.")),
        ("E3", "Layout" if is_en else "表达·版面", "Visuals & Page" if is_en else "图表实页", "s_page",
         "[0,1] · 16% of Layout" if is_en else "[0,1] · 占版面 16%", f"{r['E3']['s_page']:.2f}", r["E3"]["s_page"],
         "hybrid" if (r.get("ledger_audit") or {}).get("notes", {}).get("s_page") else "semantic",
         (r.get("ledger_audit") or {}).get("notes", {}).get("s_page") or n("s_page", "视觉素材 4 项快检与原稿语义标色/空行留白保真度。", "4-point visual asset audit plus style/breathing-room preservation.")),

        ("E4", "Wording" if is_en else "表达·文字", "Example Discipline" if is_en else "例子从属", "r_example_sub",
         "[0,1] · 30% of Wording" if is_en else "[0,1] · 占文字 30%", f"{r['E4']['r_example_sub']:.2f}", r["E4"]["r_example_sub"], "hybrid",
         (r.get("ledger_audit") or {}).get("notes", {}).get("r_example_sub") or n("r_example_sub", "结合例证占比信号核查例子是否简短从属观点、不抢戏。", "Example ratio signal plus review that examples stay subordinate to rules.")),
        ("E4", "Wording" if is_en else "表达·文字", "Sentence Clarity" if is_en else "句式流畅度", "s_purity",
         "[0,1] · 40% of Wording" if is_en else "[0,1] · 占文字 40%", f"{r['E4']['s_purity']:.2f}", r["E4"]["s_purity"], "hybrid",
         (r.get("ledger_audit") or {}).get("notes", {}).get("s_purity") or n("s_purity", f"脚本检出句级解码/套话候选 {defs_cnt} 处；专查单句多层嵌套、多重否定、汉字长数字与指代绕弯（整段废话注水唯一归干货占比）。", f"Scanned {defs_cnt} clause-level syntax/hedging candidates; checks nested clauses, double negatives, spelled-out numbers, and tangled syntax (macro fluff belongs solely to Substance Ratio).")),
        ("E4", "Wording" if is_en else "表达·文字", "Term Clarity" if is_en else "术语易懂", "r_term",
         "[0,1] · 30% of Wording" if is_en else "[0,1] · 占文字 30%", f"{r['E4']['r_term']:.2f}", r["E4"]["r_term"], "hybrid",
         (r.get("ledger_audit") or {}).get("notes", {}).get("r_term") or n("r_term", "结合生僻字/超纲词扫描核查专词首现处是否就地解释。", "Rare word/NGSL scan plus inline definition check on first mention.")),
    ]

    src_labels = {
        "auto": ("Auto Formula" if is_en else "纯脚本直出"),
        "hybrid": ("Script + Review" if is_en else "脚本信号+折算"),
        "semantic": ("Semantic Probe" if is_en else "纯语义评定"),
        "na": ("N/A (Disabled)" if is_en else "本场景不适用"),
    }
    return [
        {
            "layer": layer, "group": grp, "name": nm, "key": key,
            "spec": spec, "val": val,
            "health": "na" if (src == "na" or raw_num is None) else _metric_health(key, raw_num),
            "src": src, "srcLabel": src_labels[src], "note": note,
            "noteHtml": _fmt_ledger_note(note),
        }
        for layer, grp, nm, key, spec, val, raw_num, src, note in specs
    ]


def _compact_clause(val, max_len=78):
    """Extract a crisp, self-contained 1-line summary from a string or list."""
    if isinstance(val, (list, tuple)):
        parts = [str(x).strip() for x in val if str(x).strip()]
        raw = "；".join(parts)
    else:
        raw = str(val or "").strip()
    if not raw:
        return ""
    raw = re.sub(r"\s+", " ", raw).strip()
    # Strip leading circled number or bullet
    raw = re.sub(r"^[①②③④⑤⑥⑦⑧⑨⑩\-•*]\s*", "", raw).strip()
    if len(raw) <= max_len:
        return raw
    # Try cutting cleanly at a natural punctuation boundary
    cut = raw[:max_len]
    for sep in ("。", "；", ". ", "; ", "，", ", "):
        pos = cut.rfind(sep)
        if pos >= int(max_len * 0.55):
            return cut[:pos + (1 if sep in ("。", "；", "，") else 0)].rstrip("，,;； ") + "…"
    return cut.rstrip(" ，,;；") + "…"


def _pick_top_rx(rx_refs, diag_primary, limit=3):
    """Pick top prescriptions by delta_v, ensuring balanced representation if both tracks exist."""
    if not rx_refs:
        return []
    ranked = sorted(
        (ref for ref in rx_refs if ref.get("after")),
        key=lambda x: (-(float(x["delta_v"]) if x.get("delta_v") is not None else -1.0), x["order"]),
    )
    if len(ranked) <= limit:
        return ranked
    tracks = {r["track"] for r in ranked if r["track"]}
    if len(tracks) >= 2:
        picked = ranked[:limit]
        picked_tracks = {r["track"] for r in picked}
        if len(picked_tracks) == 1:
            missing_t = "expression" if "content" in picked_tracks else "content"
            other = next((r for r in ranked if r["track"] == missing_t), None)
            if other:
                picked[-1] = other
        return picked
    return ranked[:limit]


def _split_subclauses(val):
    """Break a paragraph or list into concise sub-bullet strings (2-3 items max)."""
    if isinstance(val, (list, tuple)):
        return [str(x).strip() for x in val if str(x).strip()]
    text = str(val or "").strip()
    if not text:
        return []
    if len(_CIRCLED_RE.findall(text)) >= 2:
        parts = [p.strip().rstrip("；;。") for p in _CIRCLED_RE.split(text)[1:] if p.strip()]
        if parts:
            return parts
    sep = "；" if "；" in text else ("; " if "; " in text and len(text) > 55 else None)
    if sep:
        parts = [p.strip().rstrip("；;。") for p in text.split(sep) if p.strip()]
        if len(parts) >= 2:
            return parts
    if len(text) > 65:
        sents = _split_sentences(text)
        if len(sents) >= 2:
            return sents
    return [text]


def _parse_issue_item(item):
    """Normalize a core_issue (dict or string) into (tag, title, sub_bullets)."""
    if isinstance(item, dict):
        tag = str(item.get("tag") or "").strip()
        title = str(item.get("title") or "").strip()
        detail = item.get("points") if item.get("points") is not None else item.get("detail", "")
        subs = _split_subclauses(detail)
        return tag, title, subs
    raw = str(item or "").strip()
    if not raw:
        return "", "", []
    # Split on first colon or em-dash into headline + detail bullets
    for sep in ("：", ": ", "——", " — "):
        idx = raw.find(sep)
        if 4 <= idx <= 42:
            head = raw[:idx].strip()
            rest = raw[idx + len(sep):].strip()
            return "", head, _split_subclauses(rest)
    subs = _split_subclauses(raw)
    if len(subs) >= 2:
        return "", subs[0], subs[1:]
    return "", raw, []


def _build_banner_verdict(value_model, scan, revision_diff, rx_refs, lang="zh"):
    """Build a direct, document-specific 1-line headline + concrete sub-line (never abstract)."""
    is_en = (lang == "en")
    s = value_model["scores"]
    diag = value_model.get("diagnosis") or {}
    es = value_model.get("executive_summary") or {}

    if es.get("headline"):
        return str(es["headline"]).strip(), str(es.get("verdict") or "").strip()

    if revision_diff is not None:
        sd = revision_diff.get("score_delta") or {}
        ratio_pct = round((revision_diff.get("char_ratio") or 1.0) * 100, 1)
        if is_en:
            hl = (
                f'Revised Score {s["V"]}/100 ({sd.get("delta_V", 0):+g}): '
                f'Word Tax {sd.get("delta_tax", 0):+g} pts, Length {ratio_pct}% of Baseline'
            )
            sub = f'Content {s["C"]} ({sd.get("delta_C", 0):+g}) × Readability {s["E"]}% ({sd.get("delta_E", 0):+g}%).'
        else:
            hl = (
                f'改后 {s["V"]} 分（{sd.get("delta_V", 0):+g}）：'
                f'表达税 {sd.get("delta_tax", 0):+g} 分，篇幅占原稿 {ratio_pct}%'
            )
            sub = f'内容分 {s["C"]}（{sd.get("delta_C", 0):+g}）× 读懂率 {s["E"]}%（{sd.get("delta_E", 0):+g}%）。'
        return hl, sub

    # Initial mode: derive concrete headline from actual top levers or top issues
    roi = value_model.get("rewrite_roi") or []
    top_levers = [re.sub(r"（[^）]*）|\([^)]*\)", "", str(x.get("lever", ""))).strip() for x in roi[:2] if x.get("delta_v", 0) > 0]
    if diag.get("primary") == "both_strong":
        hl = (
            f'Score {s["V"]}/100 (Word Tax -{s["tax"]}): Ready to Publish'
            if is_en else f'当前 {s["V"]} 分（表达税仅 −{s["tax"]} 分）：干货扎实、读懂率高，可直接发布'
        )
        sub = ""
        return hl, sub
    if top_levers:
        lev_txt = (" + " if is_en else " + ").join(top_levers)
        hl = (
            f'Score {s["V"]}/100 (Word Tax -{s["tax"]}): Prioritize "{lev_txt}"'
            if is_en else f'当前 {s["V"]} 分（表达税 −{s["tax"]} 分）：优先抓「{lev_txt}」'
        )
    else:
        hl = diag.get("label", "")
    sub = (
        f'Content {s["C"]}/100 × Readability {s["E"]}% — see the specific gaps and top fixes below.'
        if is_en else f'内容分 {s["C"]} × 读懂率 {s["E"]}%；下方按「具体问题 → 最先改法」逐条拆解。'
    )
    return hl, sub


def _build_executive_digest(value_model, scan, revision_diff, rx_refs, lang="zh", show_actions=True):
    """Build a structured, scannable Executive Summary inside the top diagnosis banner."""
    is_en = (lang == "en")
    s = value_model["scores"]
    diag = value_model.get("diagnosis") or {}
    es = value_model.get("executive_summary") or {}
    max_issue_len = 135 if is_en else 78
    max_how_len = 115 if is_en else 64

    def _render_sub_html(subs):
        if not subs:
            return ""
        if len(subs) == 1:
            return f'<p class="wt-sum-sub-p">{_fmt_inline_lead(subs[0])}</p>'
        return '<ul class="wt-sum-sub">' + "".join(f'<li>{_fmt_inline_lead(x)}</li>' for x in subs[:3]) + '</ul>'

    def _render_issue_card(idx, tag, title_txt, subs, pill_cls="wt-pill-err"):
        tag_html = f'<span class="wt-pill {pill_cls}" style="padding:1px 7px;font-size:11px">{_e(tag)}</span>' if tag else ""
        idx_cls = "wt-sum-idx wt-sum-idx-err" if revision_diff is None else "wt-sum-idx"
        return (
            '<div class="wt-sum-item">'
            f'<div class="wt-sum-item-hd"><span class="{idx_cls}">{idx}</span>{tag_html}<strong>{_e(title_txt)}</strong></div>'
            f'{_render_sub_html(subs)}'
            '</div>'
        )

    def _render_action_card(idx, badge_html, title_html, gain_html, steps_val):
        subs = _split_subclauses(steps_val)
        return (
            '<div class="wt-sum-item">'
            f'<div class="wt-sum-item-hd"><span class="wt-sum-idx">{idx}</span>{badge_html}{title_html}{gain_html}</div>'
            f'{_render_sub_html(subs)}'
            '</div>'
        )

    def _render_keep_strip(keep_val):
        if not keep_val:
            return ""
        pts = _split_subclauses(keep_val)
        lbl = "Worth Keeping" if is_en else "值得保留（改稿别误删）"
        if len(pts) >= 2:
            lis = "".join(f'<li>{_fmt_inline_lead(p)}</li>' for p in pts[:3])
            return f'<div class="wt-sum-keep"><strong class="wt-ok">{lbl}</strong><ul class="wt-sum-keep-ul">{lis}</ul></div>'
        return f'<div class="wt-sum-keep"><strong class="wt-ok">{lbl}{": " if is_en else "："}</strong>{_fmt_inline_lead(pts[0])}</div>'

    # ---- Revision Mode Digest ----
    if revision_diff is not None:
        sd = revision_diff.get("score_delta") or {}
        ratio_pct = round((revision_diff.get("char_ratio") or 1.0) * 100, 1)
        left_cards = []
        if es.get("core_issues"):
            for i, it in enumerate(es["core_issues"][:3], 1):
                tag, ttl, subs = _parse_issue_item(it)
                left_cards.append(_render_issue_card(i, tag, ttl, subs, pill_cls="wt-pill-blue"))
        else:
            auto_rows = []
            if sd:
                prev_v = round(s["V"] - sd.get("delta_V", 0), 2)
                prev_v = int(prev_v) if float(prev_v).is_integer() else prev_v
                prev_tax = round(s["tax"] - sd.get("delta_tax", 0), 2)
                prev_tax = int(prev_tax) if float(prev_tax).is_integer() else prev_tax
                if is_en:
                    auto_rows.append(("Score", f'Final Score {prev_v:g} → {s["V"]:g} ({sd["delta_V"]:+g})',
                                      [f'Word Tax -{prev_tax:g} → -{s["tax"]:g} ({sd["delta_tax"]:+g})', f'Readability {s["E"]}%']))
                else:
                    auto_rows.append(("得分", f'实际得分 {prev_v:g} → {s["V"]:g}（{sd["delta_V"]:+g}）',
                                      [f'表达税 −{prev_tax:g} → −{s["tax"]:g}（{sd["delta_tax"]:+g}）', f'读懂率升至 {s["E"]}%']))
            if is_en:
                auto_rows.append(("Length", f'{revision_diff["prev_chars"]:,} → {revision_diff["new_chars"]:,} chars ({ratio_pct}%)',
                                  ["Over 105% cap" if revision_diff["over_word_budget"] else "Within <= 105% word budget"]))
            else:
                auto_rows.append(("篇幅", f'{revision_diff["prev_chars"]:,} → {revision_diff["new_chars"]:,} 字（占原稿 {ratio_pct}%）',
                                  ["超出 105% 字数上限" if revision_diff["over_word_budget"] else "符合 ≤ 105% 改稿字数预算"]))
            alerts = revision_diff.get("alerts") or []
            if alerts:
                auto_rows.append(("Alert" if is_en else "提醒", "Guardrail Notice" if is_en else "核查提醒", [_compact_clause(alerts[0], max_issue_len)]))
            else:
                auto_rows.append(("Pass" if is_en else "底线", "Guardrails All Green" if is_en else "质量底线全绿",
                                  ["Zero style regression; no content double-counting" if is_en else "无样式退化，未发生内容重复计奖"]))
            for i, (tg, ttl, subs) in enumerate(auto_rows, 1):
                left_cards.append(_render_issue_card(i, tg, ttl, subs, pill_cls="wt-pill-ok"))

        right_cards = []
        if show_actions and es.get("top_actions"):
            for i, act in enumerate(es["top_actions"][:3], 1):
                if isinstance(act, dict):
                    t_id = act.get("target_id") or ""
                    g = f'<span class="wt-pill wt-pill-ok" style="padding:1px 7px;font-size:11px">+{_e(act["delta_v"])}</span>' if act.get("delta_v") is not None else ""
                    title_html = (
                        f'<a href="#{_e(t_id)}" class="wt-sum-jump" data-rx-jump="{_e(t_id)}">{_e(act.get("title", ""))} →</a>'
                        if t_id else f'<strong>{_e(act.get("title", ""))}</strong>'
                    )
                    steps_val = act.get("steps") if act.get("steps") is not None else act.get("how", "")
                    right_cards.append(_render_action_card(i, "", title_html, g, steps_val))
                else:
                    _, ttl, subs = _parse_issue_item(act)
                    right_cards.append(_render_action_card(i, "", f'<strong>{_e(ttl)}</strong>', "", subs))
        elif show_actions and rx_refs:
            for i, r in enumerate(_pick_top_rx(rx_refs, diag.get("primary"), limit=3), 1):
                g = f'<span class="wt-pill wt-pill-ok" style="padding:1px 7px;font-size:11px">+{_e(r["delta_v"])}</span>' if r.get("delta_v") is not None else ""
                title_html = f'<a href="#{r["id"]}" class="wt-sum-jump" data-rx-jump="{r["id"]}">{_e(r["title"])} →</a>'
                right_cards.append(_render_action_card(i, "", title_html, g, r.get("after", "")))

        left_hd = "Key Revision Takeaways & Remaining Gaps" if is_en else "本次复评核心进展与剩余缺口"
        right_hd = "Optional Next Steps" if is_en else "后续选做提分项（点击直达）"
        keep_html = _render_keep_strip(es.get("keep"))
        return (
            '<div class="wt-sum-grid">'
            + (f'<div class="wt-sum-box"><div class="wt-sum-hd"><span>{left_hd}</span></div><div class="wt-sum-items">{"".join(left_cards)}</div></div>' if left_cards else "")
            + (f'<div class="wt-sum-box"><div class="wt-sum-hd"><span>{right_hd}</span></div><div class="wt-sum-items">{"".join(right_cards)}</div></div>' if right_cards else '')
            + '</div>' + keep_html
        )

    # ---- Initial Evaluation Digest ----
    top_rx = _pick_top_rx(rx_refs, diag.get("primary"), limit=3)

    # Left box: Structured concrete problems
    def _issue_pill_cls(tag_txt):
        t = str(tag_txt or "")
        if any(k in t for k in ("硬伤", "错误", "冲突", "失真", "缺失", "Critical", "Error")):
            return "wt-pill-err"
        if any(k in t for k in ("文字墙", "版面", "疲劳", "表达", "配图", "Layout", "Word Tax")):
            return "wt-pill-expr"
        if any(k in t for k in ("内容", "归因", "口径", "注水", "盲区", "Content", "Gap")):
            return "wt-pill-content"
        return "wt-pill-warn"

    issue_cards = []
    if es.get("core_issues"):
        for i, it in enumerate(es["core_issues"][:3], 1):
            tag, ttl, subs = _parse_issue_item(it)
            issue_cards.append(_render_issue_card(i, tag, ttl, subs, pill_cls=_issue_pill_cls(tag)))
    elif top_rx:
        for i, r in enumerate(top_rx, 1):
            tag = (
                ("Content" if is_en else "补内容") if r["track"] == "content"
                else ("Word Tax" if is_en else "降表达税") if r["track"] == "expression"
                else r["code"]
            )
            p_cls = "wt-pill-content" if r["track"] == "content" else "wt-pill-expr"
            desc = _compact_clause(r.get("why") or r.get("before") or "", max_issue_len)
            issue_cards.append(_render_issue_card(i, tag, r.get("title", ""), [desc] if desc else [], pill_cls=p_cls))
    else:
        issues = [p for p in value_model.get("probes", []) if p.get("verdict") in ("partial", "fail")]
        for i, p in enumerate(issues[:3], 1):
            issue_cards.append(_render_issue_card(i, "", p["question"], [_compact_clause(p["finding"], max_issue_len)], pill_cls="wt-pill-warn"))

    # Right box: Concrete Top 3 fixes with click-to-jump + structured sub-steps
    action_cards = []
    if es.get("top_actions"):
        for i, act in enumerate(es["top_actions"][:3], 1):
            if isinstance(act, dict):
                t_id = act.get("target_id") or (top_rx[i - 1]["id"] if i - 1 < len(top_rx) else "")
                trk = str(act.get("track") or "").lower()
                badge = ""
                if trk == "content":
                    badge = f'<span class="wt-pill wt-pill-content" style="padding:1px 7px;font-size:11px">{"Content" if is_en else "补内容"}</span>'
                elif trk in ("expression", "wordtax", "word_tax"):
                    badge = f'<span class="wt-pill wt-pill-expr" style="padding:1px 7px;font-size:11px">{"Word Tax" if is_en else "降表达税"}</span>'
                elif trk in ("research", "study", "investigation", "r"):
                    badge = f'<span class="wt-pill wt-pill-warn" style="padding:1px 7px;font-size:11px">{"Research" if is_en else "补研究"}</span>'
                gain = f'<span class="wt-pill wt-pill-ok" style="padding:1px 7px;font-size:11px">+{_e(act["delta_v"])}</span>' if act.get("delta_v") is not None else ""
                title_html = (
                    f'<a href="#{_e(t_id)}" class="wt-sum-jump" data-rx-jump="{_e(t_id)}">{_e(act.get("title", ""))} →</a>'
                    if t_id else f'<strong>{_e(act.get("title", ""))}</strong>'
                )
                steps_val = act.get("steps") if act.get("steps") is not None else act.get("how", "")
                action_cards.append(_render_action_card(i, badge, title_html, gain, steps_val))
            else:
                _, ttl, subs = _parse_issue_item(act)
                action_cards.append(_render_action_card(i, "", f'<strong>{_e(ttl)}</strong>', "", subs))
    elif top_rx:
        for i, r in enumerate(top_rx, 1):
            badge = (
                f'<span class="wt-pill wt-pill-content" style="padding:1px 7px;font-size:11px">{"Content" if is_en else "补内容"}</span>' if r["track"] == "content"
                else f'<span class="wt-pill wt-pill-expr" style="padding:1px 7px;font-size:11px">{"Word Tax" if is_en else "降表达税"}</span>' if r["track"] == "expression"
                else f'<span class="wt-pill wt-pill-warn" style="padding:1px 7px;font-size:11px">{"Research" if is_en else "补研究"}</span>' if r["track"] == "research"
                else f'<span class="wt-pill" style="padding:1px 7px;font-size:11px">{_e(r["code"])}</span>'
            )
            gain = f'<span class="wt-pill wt-pill-ok" style="padding:1px 7px;font-size:11px">+{_e(r["delta_v"])}</span>' if r.get("delta_v") is not None else ""
            title_html = f'<a href="#{r["id"]}" class="wt-sum-jump" data-rx-jump="{r["id"]}">{_e(r["title"])} →</a>'
            action_cards.append(_render_action_card(i, badge, title_html, gain, r.get("after", "")))

    # Bottom strip: Worth keeping
    keep_val = es.get("keep")
    if not keep_val:
        c_in = value_model["inputs"]["content"]
        non_obv = next((p["finding"] for p in (value_model.get("probes") or []) if p.get("id") == "non_obvious"), "")
        if (c_in.get("s_insight") or 0.0) >= 7.5 and non_obv:
            keep_val = _compact_clause(non_obv, 130 if is_en else 78)
        elif s["C"] >= 80:
            keep_val = (
                f'Strong underlying substance (Content Score {s["C"]}/100) — focus on reducing Word Tax without trimming core evidence.'
                if is_en else f'底稿干货扎实（内容分 {s["C"]}/100），改稿重点放在降表达税与对齐口径，避免误删核心数据与结论。'
            )
    keep_html = _render_keep_strip(keep_val)

    if not issue_cards and not action_cards:
        return keep_html
    left_hd = "Key Problems" if is_en else "具体问题是什么（按严重度）"
    right_hd = "Top 3 Fixes to Do First (Click to Jump)" if is_en else "最先怎么改（按预计提分，点击直达）"
    return (
        '<div class="wt-sum-grid">'
        + (f'<div class="wt-sum-box"><div class="wt-sum-hd"><span>{left_hd}</span></div><div class="wt-sum-items">{"".join(issue_cards)}</div></div>' if issue_cards else "")
        + (f'<div class="wt-sum-box"><div class="wt-sum-hd"><span>{right_hd}</span></div><div class="wt-sum-items">{"".join(action_cards)}</div></div>' if action_cards else '')
        + '</div>' + keep_html
    )


def render_standard_html(title, scan, value_model, *, lens_report=None, lenses_mod=None,
                         revision_diff=None, lang="zh", density_alerts=None,
                         density_advisories=None, opening_html="", opening_css=""):
    """Render the WordTax Three-Layer Diagnostic HTML (dual-environment identical)."""
    is_en = (lang == "en")
    s = value_model["scores"]
    w = value_model["profile_weights"]
    c = value_model["inputs"]["content"]
    r = value_model["inputs"]["readability"]
    diag = value_model.get("diagnosis") or {}
    ex = value_model.get("exemptions") or {}
    total_chars = int((scan or {}).get("total_chars") or 0)
    score_per_1k = round(s["V"] / (total_chars / 1000.0), 2) if total_chars > 0 else None

    diag_map = {
        "both_strong": ("wt-banner-ok", "wt-ok"),
        "expression": ("wt-banner-expr", "wt-expr"),
        "content": ("wt-banner-content", "wt-content"),
        "both": ("wt-banner-warn", "wt-warn"),
        "truth_gate": ("wt-banner-err", "wt-err"),
    }
    b_cls, verdict_cls = diag_map.get(diag.get("primary"), ("wt-banner-warn", "wt-warn"))
    v_num_cls = "wt-ok" if s["V"] >= 85 else "wt-warn" if s["V"] >= 50 else "wt-err"
    ro = value_model.get("reader_outcome") or {}
    is_spot = (ro.get("source") == "lite_spot_check")
    if value_model.get("spot_check_blocked"):
        band_pill_cls = "wt-pill-err"
    else:
        band_pill_cls = (
            "wt-pill-ok" if s["V"] >= 85 else
            "wt-pill-warn" if s["V"] >= 50 else "wt-pill-err"
        )
    tax_card_cls = "wt-kpi wt-kpi-tax-ok" if s["tax"] <= 8 else "wt-kpi wt-kpi-tax"
    tax_num_cls = "wt-ok" if s["tax"] <= 8 else "wt-warn" if s["tax"] <= 18 else "wt-err"

    # ---- Layer 1: Hero, Diagnosis Banner, 4 KPI Cards, Waterfall SVG ----
    cw, res_max_f, lean_max_f, rig_max_f, dec_max_f = _scenario_caps(s)
    res_max_i, lean_max_i, rig_max_i, dec_max_i = format(res_max_f, "g"), format(lean_max_f, "g"), format(rig_max_f, "g"), format(dec_max_f, "g")
    ctx_pills = [
        f'<span class="wt-pill">WordTax v{value_model["version"]}</span>',
        f'<span class="wt-pill">{_e(value_model["profile_label"])}</span>',
    ]
    if lens_report:
        scen_str = f'{lens_report["scenario_label"]} · {lens_report["sub_scenario_label"]}' if lens_report.get("sub_scenario_label") else lens_report["scenario_label"]
        ctx_pills.append(f'<span class="wt-pill">{_e(lens_report["audience_label"])} × {_e(scen_str)}</span>')
    if revision_diff:
        ctx_pills.append(f'<span class="wt-pill wt-pill-blue">{"Revision Diff" if is_en else "复评对比"}</span>')
    if is_spot:
        st_ro = ro.get("status")
        ro_pill_cls = "wt-pill-err" if st_ro == "blocked" else "wt-pill-warn" if st_ro in ("pending", "gaps") else "wt-pill-ok"
        ro_pill_txt = (
            f'Spot-Check {st_ro.upper()} · Critical {ro["critical_met"]}/{ro["critical_total"]}'
            if is_en else
            f'盲读抽查{"拦截" if st_ro == "blocked" else "待补" if st_ro in ("pending", "gaps") else "通过"} · 关键题 {ro["critical_met"]}/{ro["critical_total"]}'
        )
        ctx_pills.append(f'<span id="reader-outcome" class="wt-pill {ro_pill_cls}">{_e(ro_pill_txt)}</span>')
    else:
        ctx_pills.append(
            f'<span id="reader-outcome" class="wt-pill">{"Lite Static Estimate · Unmeasured" if is_en else "Lite 静态预估 · 未盲读"}</span>'
        )

    sd = (revision_diff or {}).get("score_delta")
    def _delta_badge(val, suffix="", invert=False):
        if val is None:
            return ""
        good = (val <= 0) if invert else (val >= 0)
        cls = "wt-ok" if good else "wt-err"
        return f'<span class="wt-xs wt-bold {cls}">{val:+g}{suffix}</span>'

    v_delta = _delta_badge(sd["delta_V"]) if sd else ""
    c_delta = _delta_badge(sd["delta_C"]) if sd else ""
    e_delta = _delta_badge(sd["delta_E"], "%") if sd else ""
    tax_delta = _delta_badge(sd["delta_tax"], invert=True) if sd else ""

    k1k_txt = (
        (f"Score per 1k: {score_per_1k}" if is_en else f"千字得分 {score_per_1k}")
        if score_per_1k is not None else ""
    )
    waterfall_svg = _build_waterfall_svg(value_model, lang=lang)
    waterfall_note = _waterfall_takeaway(value_model, lang=lang)

    # ---- Layer 2: Adaptive Tab 1 (Revision Mode vs Initial Prescription Mode) ----
    is_rev = revision_diff is not None
    prescriptions = value_model.get("prescriptions") or []
    rx_count_sfx = f" ({len(prescriptions)})" if prescriptions and not is_rev else ""
    tab1_label = (
        ("1. Revision & Word Tax Reduction" if is_en else "1. 减税成果与瘦身对比")
        if is_rev else
        (f"1. Rewrite Prescriptions{rx_count_sfx}" if is_en else f"1. 改稿处方单{rx_count_sfx}")
    )

    # Guardrails bar (two crisp inline items)
    guardrail_html = (
        '<div class="wt-guardrail">'
        f'<strong>{"Two Rewrite Guardrails" if is_en else "改稿两条底线"}</strong>'
        f'<span>{"1) Word budget <= 105% (add one, trim one)" if is_en else "① 字数预算 ≤ 105%（加一减一，防止越改越胖）"}</span>'
        f'<span>{"2) Keep existing visual color anchors & whitespace" if is_en else "② 保留原稿有效语义标色与空行留白"}</span>'
        '</div>'
    )

    # Prescriptions (3-Track: Desk Content Fixes & Word Tax [Rewrite Ceiling] vs. Additional Research [Raise Ceiling])
    def _norm_track(rx):
        raw = str(rx.get("track") or "").strip().lower()
        if raw in ("research", "study", "investigation", "r"):
            return "research"
        if raw in ("content", "substance", "c"):
            return "content"
        if raw in ("expression", "wordtax", "word_tax", "readability", "e"):
            return "expression"
        return ""

    rx_refs = []
    def _render_rx_card(rx, idx, track, source_index):
        card_id = f"rx-card-{source_index}"
        gain_txt = f'+{rx["delta_v"]}' if rx.get("delta_v") is not None else ""
        is_c = (track == "content")
        if is_c:
            pill_cls = "wt-pill wt-pill-content"
            pill_lbl = f'{"Content Edit · C" if is_en else "改稿补内容 · C"}{idx}'
            lbl_before = "Content Gap (Before)" if is_en else "原内容缺口 / 问题（改前）"
            lbl_why = "Why It Hurts Content Score" if is_en else "为什么拉低内容分（依据 / 逻辑 / 决策缺口）"
            lbl_after = "Recommended Content Fix (After)" if is_en else "内容补强与修正方案（改后）"
        elif track == "research":
            pill_cls = "wt-pill wt-pill-warn"
            pill_lbl = f'{"Research · R" if is_en else "补充研究 · R"}{idx}'
            lbl_before = "Research Gap (Missing Evidence)" if is_en else "当前研究盲区（缺少的新数据 / 调研）"
            lbl_why = "Why Editing Alone Cannot Fix This" if is_en else "为什么光靠改稿解决不了（需补研究突破上限）"
            lbl_after = "Recommended Research & Deliverable" if is_en else "建议补充的研究内容与产出"
        elif track == "expression":
            pill_cls = "wt-pill wt-pill-expr"
            pill_lbl = f'{"Word Tax · E" if is_en else "降表达税 · E"}{idx}'
            lbl_before = "Before (Original Excerpt)" if is_en else "原文病灶（改前）"
            lbl_why = "Why It Pays Word Tax" if is_en else "为什么交了表达税（读者体感）"
            lbl_after = "After (Ready-to-Use Rewrite)" if is_en else "可直接照抄的改后示范"
        else:
            pill_cls = "wt-pill"
            pill_lbl = f"P{idx}"
            lbl_before = "Before (Original Excerpt)" if is_en else "原文病灶（改前）"
            lbl_why = "Why It Pays Word Tax" if is_en else "为什么交了表达税（读者体感）"
            lbl_after = "After (Ready-to-Use Rewrite)" if is_en else "可直接照抄的改后示范"
        rx_refs.append({
            "id": card_id,
            "order": len(rx_refs),
            "track": track,
            "code": pill_lbl,
            "title": rx.get("title", ""),
            "delta_v": rx.get("delta_v"),
            "before": rx.get("before", ""),
            "why": rx.get("why", ""),
            "after": rx.get("after", ""),
        })
        loc_txt = str(rx.get("location") or "").strip()
        loc_line = (
            f'<div class="wt-rx-loc">{"Location: " if is_en else "位置："}{_e(loc_txt)}</div>'
            if loc_txt else ""
        )
        why_val = rx.get("why", "")
        why_html = ""
        if why_val:
            why_inner = _render_scannable_html(why_val, muted=False) if isinstance(why_val, (list, tuple)) else _fmt_inline_lead(str(why_val))
            why_html = (
                '<div class="wt-rx-why-bar">'
                f'<span class="wt-rx-why-tag">{lbl_why}</span>'
                f'<div class="wt-rx-why-txt">{why_inner}</div>'
                '</div>'
            )

        # Build 1-to-1 row-paired Before -> After mapping when items align, else side-by-side pair
        explicit_pairs = rx.get("pairs")
        b_raw = rx.get("before", "")
        a_raw = rx.get("after", "")
        paired_rows = []
        if isinstance(explicit_pairs, list) and explicit_pairs:
            for item in explicit_pairs:
                if isinstance(item, dict):
                    paired_rows.append((str(item.get("before") or "").strip(), str(item.get("after") or "").strip()))
        elif (
            isinstance(b_raw, (list, tuple))
            and isinstance(a_raw, (list, tuple))
            and len(b_raw) == len(a_raw)
            and len(b_raw) >= 2
        ):
            paired_rows = [(str(b).strip(), str(a).strip()) for b, a in zip(b_raw, a_raw)]

        if paired_rows:
            row_htmls = []
            for p_idx, (b_txt, a_txt) in enumerate(paired_rows, 1):
                row_htmls.append(
                    '<div class="wt-rx-pair-row">'
                    '<div class="wt-rx-cell wt-rx-before">'
                    f'<span class="wt-rx-num wt-rx-num-err">{p_idx}</span>'
                    f'<div class="wt-rx-cell-txt"><div class="wt-rx-mob-lbl wt-err">{lbl_before}</div>{_fmt_inline_lead(b_txt)}</div>'
                    '</div>'
                    '<div class="wt-rx-arrow" aria-hidden="true">→</div>'
                    '<div class="wt-rx-cell wt-rx-after">'
                    f'<span class="wt-rx-num wt-rx-num-ok">{p_idx}</span>'
                    f'<div class="wt-rx-cell-txt"><div class="wt-rx-mob-lbl wt-ok">{lbl_after}</div>{_fmt_inline_lead(a_txt)}</div>'
                    '</div>'
                    '</div>'
                )
            compare_html = (
                '<div class="wt-rx-pairs">'
                f'<div class="wt-rx-pair-hd"><span class="wt-err">{lbl_before}</span><span></span><span class="wt-ok">{lbl_after}</span></div>'
                + "".join(row_htmls)
                + '</div>'
            )
        else:
            compare_html = (
                '<div class="wt-rx-pairs">'
                f'<div class="wt-rx-pair-hd"><span class="wt-err">{lbl_before}</span><span></span><span class="wt-ok">{lbl_after}</span></div>'
                '<div class="wt-rx-pair-row">'
                f'<div class="wt-rx-box wt-rx-before"><div class="wt-rx-mob-lbl wt-err">{lbl_before}</div>{_render_scannable_html(b_raw)}</div>'
                '<div class="wt-rx-arrow" aria-hidden="true">→</div>'
                f'<div class="wt-rx-box wt-rx-after"><div class="wt-rx-mob-lbl wt-ok">{lbl_after}</div>{_render_scannable_html(a_raw)}</div>'
                '</div>'
                '</div>'
            )

        return (
            f'<div class="wt-rx-card" id="{card_id}" data-track="{track or "all"}">'
            '<div class="wt-rx-hd" role="button" tabindex="0" aria-expanded="true">'
            '<div class="wt-rx-hd-main">'
            f'<div class="wt-rx-hd-row"><span class="{pill_cls}">{pill_lbl}</span>'
            f'<span class="wt-rx-title">{_e(rx.get("title", ""))}</span></div>'
            f'{loc_line}'
            '</div>'
            '<div class="wt-rx-hd-right">'
            + (f'<span class="wt-pill wt-pill-ok">{"Est. Gain " if is_en else "预计提分 "}{_e(gain_txt)}</span>' if gain_txt else '')
            + '<span class="wt-rx-chev" aria-hidden="true">▾</span>'
            '</div>'
            '</div>'
            '<div class="wt-rx-body">'
            f'{why_html}'
            f'{compare_html}'
            '</div></div>'
        )

    ceilings = value_model.get("ceilings") or {}
    c_res_val = float(s.get("C_research", ceilings.get("c_research", res_max_f)))
    res_gap_val = round(max(0.0, res_max_f - c_res_val), 1)
    rw_cap = int(s.get("rewrite_cap", ceilings.get("rewrite_cap", round(max(s["C"], 100.0 - res_gap_val)))))
    rw_gain = max(0, rw_cap - int(s["V"]))

    has_tracks = any(_norm_track(rx) for rx in prescriptions)
    rx_section_html = ""
    if prescriptions:
        if has_tracks:
            c_items = [(j, rx) for j, rx in enumerate(prescriptions, 1) if _norm_track(rx) == "content"]
            e_items = [(j, rx) for j, rx in enumerate(prescriptions, 1) if _norm_track(rx) == "expression" or not _norm_track(rx)]
            r_items = [(j, rx) for j, rx in enumerate(prescriptions, 1) if _norm_track(rx) == "research"]
            toolbar_html = ""
            if len(prescriptions) >= 2:
                flt_btns = (
                    f'<button type="button" class="wt-flt-btn wt-rx-flt" data-rx="all" aria-pressed="true">{"All" if is_en else "全部"} ({len(prescriptions)})</button>'
                    + (f'<button type="button" class="wt-flt-btn wt-rx-flt" data-rx="content" aria-pressed="false">{"Content Edits" if is_en else "只看改稿补内容"} ({len(c_items)})</button>' if c_items else '')
                    + (f'<button type="button" class="wt-flt-btn wt-rx-flt" data-rx="expression" aria-pressed="false">{"Word Tax Fixes" if is_en else "只看降表达税"} ({len(e_items)})</button>' if e_items else '')
                    + (f'<button type="button" class="wt-flt-btn wt-rx-flt" data-rx="research" aria-pressed="false">{"Needs Research" if is_en else "只看补充研究"} ({len(r_items)})</button>' if r_items else '')
                )
                toolbar_html = (
                    '<div class="wt-rx-toolbar">'
                    f'<div class="wt-flex-wrap" role="group" aria-label="{"Filter prescriptions" if is_en else "筛选改稿建议"}">{flt_btns}</div>'
                    f'<button type="button" class="wt-flt-btn" id="wt-rx-toggle-all" data-collapsed="false">{"Collapse All" if is_en else "折叠为清单视图"}</button>'
                    '</div>'
                )
            c_block = ""
            e_block = ""
            r_block = ""
            if c_items:
                c_cards = "".join(_render_rx_card(rx, i, "content", j) for i, (j, rx) in enumerate(c_items, 1))
                c_block = (
                    '<div class="wt-stack-sm wt-rx-group" id="rx-content" data-rx-group="content">'
                    f'<div class="wt-flex-between"><h2>{"Content Fixes — Raise Content Score (Editable with Existing Material)" if is_en else "一、内容本身修改建议（提内容分 · 改稿可赚，基于现有材料修矛盾/补口径）"}</h2>'
                    f'<span class="wt-pill wt-pill-content">{len(c_items)} {"items" if is_en else "条"}</span></div>'
                    + c_cards + '</div>'
                )
            if e_items:
                e_cards = "".join(_render_rx_card(rx, i, "expression", j) for i, (j, rx) in enumerate(e_items, 1))
                e_block = (
                    '<div class="wt-stack-sm wt-rx-group" id="rx-expression" data-rx-group="expression">'
                    f'<div class="wt-flex-between"><h2>{"Word Tax Fixes — Raise Readability Rate (Editable Directly)" if is_en else "二、降表达税修改建议（提读懂率 · 改稿可赚）"}</h2>'
                    f'<span class="wt-pill wt-pill-expr">{len(e_items)} {"items" if is_en else "条"}</span></div>'
                    + e_cards + '</div>'
                )
            if r_items:
                r_cards = "".join(_render_rx_card(rx, i, "research", j) for i, (j, rx) in enumerate(r_items, 1))
                r_note = (
                    f'Research Value currently scores <strong>{c_res_val:.1f} / {res_max_i}</strong> (gap -{res_gap_val:g}), which sets this document\'s hard Rewrite Ceiling at <strong>{rw_cap}/100</strong>. The items below require <strong>new data pulls, external verification, experiments, or business alignment</strong> to raise that ceiling.'
                    if is_en else
                    f'本文当前「研究价值」得 <strong>{c_res_val:.1f} / {res_max_i} 分</strong>（缺口 −{res_gap_val:g} 分），决定了不动研究时的<strong>当前改稿上限为 {rw_cap} 分</strong>；以下项目需要<strong>补充新数据、外部验证、实验或业务对齐</strong>，才能把改稿上限继续抬高。'
                )
                r_block = (
                    '<div class="wt-stack-sm wt-rx-group" id="rx-research" data-rx-group="research">'
                    f'<div class="wt-flex-between"><h2>{"Additional Research Needed — Raise Document Ceiling" if is_en else "三、需补充的研究内容（研究才能赚 · 抬高文档上限）"}</h2>'
                    f'<span class="wt-pill wt-pill-warn">{len(r_items)} {"items" if is_en else "条"}</span></div>'
                    f'<div class="wt-research-note">{r_note}</div>'
                    + r_cards + '</div>'
                )
            # Bottleneck-aware ordering: put Word Tax first only when primary bottleneck is purely expression; Research follows editing
            if diag.get("primary") == "expression" and e_block and c_block:
                rx_section_html = toolbar_html + e_block + c_block + r_block
            else:
                rx_section_html = toolbar_html + c_block + e_block + r_block
        else:
            rx_blocks = [_render_rx_card(rx, idx, "", idx) for idx, rx in enumerate(prescriptions, 1)]
            untagged_toolbar = (
                f'<button type="button" class="wt-flt-btn" id="wt-rx-toggle-all" data-collapsed="false">{"Collapse All" if is_en else "折叠为清单视图"}</button>'
                if len(prescriptions) >= 2 else ""
            )
            rx_section_html = (
                '<div class="wt-stack-sm">'
                f'<div class="wt-flex-between"><h2>{"Top Before → After Rewrite Prescriptions" if is_en else "核心改稿处方卡（改前 → 改后示范）"}</h2>'
                f'<div class="wt-flex-wrap"><span class="wt-pill wt-pill-blue">{len(prescriptions)} {"items" if is_en else "条"}</span>{untagged_toolbar}</div></div>'
                + "".join(rx_blocks) + '</div>'
            )

    # Ranked Score Gain ROI table (#roi) with visual fill bars
    def _render_roi_row(i, item):
        cur_v = float(item["current"])
        tgt_v = float(item["target"])
        if tgt_v > 0:
            fill_pct = max(0.0, min(100.0, round(cur_v / tgt_v * 100.0, 1)))
            ratio_txt = f"{cur_v:.1f} / {tgt_v:g}"
            bar_html = f'<div class="wt-mini-bar"><div class="wt-mini-track"><div class="{_bar_fill_cls(fill_pct)}" style="width:{fill_pct}%"></div></div><span class="wt-mono wt-xs wt-muted">{fill_pct:.0f}%</span></div>'
        else:
            ratio_txt = f"−{cur_v:.2f} → 0"
            bar_html = f'<span class="wt-xs wt-muted">{"Fluff penalty" if is_en else "注水扣分项"}</span>'
        return (
            f'<tr><td class="wt-mono wt-bold">P{i}</td>'
            f'<td class="wt-bold" style="color:var(--wt-ink)">{_e(item["lever"])}</td>'
            f'<td>{bar_html}</td>'
            f'<td class="wt-num wt-mono wt-muted">{ratio_txt}</td>'
            f'<td class="wt-num wt-mono wt-bold wt-ok">+{item["delta_v"]}</td></tr>'
        )

    roi_rows = "".join(_render_roi_row(i, item) for i, item in enumerate(value_model["rewrite_roi"], 1))
    roi_card_html = (
        '<section id="roi" class="wt-card-flush">'
        f'<div class="wt-card-hd"><h3>{"Rewrite Priority by Score Gain" if is_en else "改稿提分优先级（按预计提分降序）"}</h3>'
        f'<span class="wt-xs wt-muted">{"Marginal Final Score gain if each lever reaches cap" if is_en else "每项展示单独补齐至上限时的预计提分"}</span></div>'
        + (f'<div class="wt-tbl-wrap"><table><thead><tr><th>{"Rank" if is_en else "顺位"}</th><th>{"Rewrite Lever" if is_en else "改稿方向"}</th><th>{"Current Fill" if is_en else "当前完成度"}</th><th class="wt-num">{"Current / Cap" if is_en else "当前 / 上限"}</th><th class="wt-num">{"Est. Score Gain" if is_en else "预计提分"}</th></tr></thead><tbody>{roi_rows}</tbody></table></div>'
           if roi_rows else f'<div style="padding:14px 16px" class="wt-muted">{"All dimensions are at cap; no rewrite needed." if is_en else "当前所有维度均已满格，无需改稿。"}</div>')
        + '</section>'
    )

    # Revision section (#revision) when baseline is provided
    rev_section_html = ""
    if is_rev:
        prev_c = revision_diff["prev_chars"]
        new_c = revision_diff["new_chars"]
        max_c = max(prev_c, new_c, 1)
        prev_pct = round(prev_c / max_c * 100, 1)
        new_pct = round(new_c / max_c * 100, 1)
        ratio_pct = round((revision_diff["char_ratio"] or 1.0) * 100, 1)
        bar_cls = "wt-bar-fill wt-bar-fill-err" if revision_diff["over_word_budget"] else "wt-bar-fill"
        alerts_li = "".join(f'<li>{_e(a)}</li>' for a in (revision_diff.get("alerts") or []))
        sd_summary = ""
        if sd:
            sd_summary = (
                '<div class="wt-grid-4">'
                f'<div class="wt-kpi"><div class="wt-kpi-label">{"Final Score Shift" if is_en else "实际得分变化"}</div><div class="wt-kpi-row"><span class="wt-kpi-num wt-ok">{sd["delta_V"]:+g}</span></div></div>'
                f'<div class="wt-kpi"><div class="wt-kpi-label">{"Word Tax Shift" if is_en else "表达税变化"}</div><div class="wt-kpi-row"><span class="wt-kpi-num {"wt-ok" if sd["delta_tax"] <= 0 else "wt-err"}">{sd["delta_tax"]:+g}</span></div></div>'
                f'<div class="wt-kpi"><div class="wt-kpi-label">{"Readability Change" if is_en else "读懂率变化"}</div><div class="wt-kpi-row"><span class="wt-kpi-num wt-ok">{sd["delta_E"]:+d}%</span></div></div>'
                f'<div class="wt-kpi"><div class="wt-kpi-label">{"Score per 1k" if is_en else "千字得分跃升"}</div><div class="wt-kpi-row"><span class="wt-kpi-num wt-ok" style="font-size:20px">{revision_diff["v_per_kchar_before"]} → {revision_diff["v_per_kchar_after"]}</span></div></div>'
                '</div>'
            )
        halo_pill = ""
        if revision_diff.get("content_halo_checked"):
            if revision_diff.get("new_external_evidence"):
                halo_pill = f'<span class="wt-pill wt-pill-blue">{"New External Evidence" if is_en else "已声明新增外部证据"}</span>'
            elif revision_diff.get("content_halo_risk"):
                halo_pill = f'<span class="wt-pill wt-pill-err">{"Content Double-Counting Alert" if is_en else "疑似内容重复计奖"}</span>'
            else:
                halo_pill = f'<span class="wt-pill wt-pill-ok">{"No Content Double-Counting" if is_en else "防重复计奖通过"}</span>'
        gate_specs = [
            ("Style Preserved" if is_en else "原稿样式", bool(revision_diff.get("style_regression"))),
            ("Table Craft" if is_en else "表格工艺", bool(revision_diff.get("table_craft_regression"))),
            ("Sheets & Widgets" if is_en else "内嵌表/交互件", bool(revision_diff.get("sheet_loss_regression") or revision_diff.get("html5_loss_regression"))),
            ("Short Headings" if is_en else "短路标标题", bool(revision_diff.get("heading_bloat_regression"))),
            ("Clean TOC" if is_en else "零目录编号", bool(revision_diff.get("toc_numbering_regression"))),
            ("No Lead Disclaimer" if is_en else "首屏零免责", bool(revision_diff.get("opening_disclaimer_alert"))),
            ("Per-Question Non-Regression" if is_en else "单题防退化", bool(revision_diff.get("per_question_regression_alert"))),
        ]
        gate_pills_html = "".join(
            f'<span class="wt-pill {"wt-pill-err" if failed else "wt-pill-ok"}">'
            f'{"✗ " if failed else "✓ "}{_e(lbl)}</span>'
            for lbl, failed in gate_specs
        )
        rev_section_html = (
            '<section id="revision" class="wt-stack-md">'
            f'{sd_summary}'
            '<div class="wt-card wt-stack-sm">'
            f'<div class="wt-flex-between"><h2>{"Word Budget, Density & Guardrail Check (Cap <= 105%)" if is_en else "改稿字数预算、阅读负担与防退化门禁（上限 ≤ 105%）"}</h2>'
            f'<div class="wt-flex-wrap">{halo_pill}<span class="wt-pill {"wt-pill-err" if revision_diff["over_word_budget"] else "wt-pill-ok"}">{ratio_pct}% {"(Over Budget)" if (is_en and revision_diff["over_word_budget"]) else "(Within Budget)" if is_en else "（超预算）" if revision_diff["over_word_budget"] else "（符合预算）"}</span></div></div>'
            f'<div class="wt-flex-wrap">{gate_pills_html}</div>'
            f'<div><div class="wt-bar-hd"><span>{"Baseline Draft" if is_en else "原稿基准"}</span><span class="wt-mono wt-bold">{prev_c:,} {"chars" if is_en else "字"}</span></div><div class="wt-bar-track"><div class="wt-bar-fill wt-bar-fill-base" style="width:{prev_pct}%"></div></div></div>'
            f'<div><div class="wt-bar-hd"><span>{"Revised Draft" if is_en else "当前修订版"}</span><span class="wt-mono wt-bold">{new_c:,} {"chars" if is_en else "字"} ({revision_diff["delta_chars"]:+d})</span></div><div class="wt-bar-track"><div class="{bar_cls}" style="width:{new_pct}%"></div></div></div>'
            f'<p class="wt-xs wt-muted">{"Table chars delta:" if is_en else "表格字数变化："} <strong class="wt-mono">{revision_diff["delta_table_chars"]:+d}</strong> · {"Avg prose delta:" if is_en else "正文均长变化："} <strong class="wt-mono">{revision_diff["delta_avg_prose_chars"]:+.1f}</strong></p>'
            + (f'<ul class="wt-list wt-err">{alerts_li}</ul>' if alerts_li else f'<p class="wt-xs wt-ok wt-bold">{"All clear: within word budget, zero style/craft/asset regression, and no content double-counting." if is_en else "全绿通过：符合改稿字数预算，样式/工艺/内嵌资产/标题/首屏均零退化，无内容重复计奖。"}</p>')
            + '</div></section>'
        )

    rw_mode = value_model.get("rewrite_mode") or {}
    rw_mode_card_html = ""
    rw_mode_pill_html = ""
    if rw_mode and not is_rev:
        rm_code = rw_mode.get("mode") or ""
        rm_cls = "wt-pill-ok" if rm_code == "surgical_patch" else ("wt-pill-warn" if rm_code == "hybrid_section_refactor" else "wt-pill-blue")
        rm_prefix = "Rewrite Mode: " if is_en else "建议改稿模式："
        rw_mode_pill_html = f'<span class="wt-pill {rm_cls}">{_e(rm_prefix + (rw_mode.get("label") or rm_code))}</span>'
        rw_mode_card_html = (
            '<div class="wt-card wt-stack-xs">'
            f'<div class="wt-flex-between"><h3>{"Recommended Rewrite Strategy" if is_en else "建议改稿策略路由"}</h3>{rw_mode_pill_html}</div>'
            f'<p class="wt-xs wt-muted">{_e(rw_mode.get("reason") or "")}</p>'
            '</div>'
        )

    # v2.7.0 P0-2: Per-Question Evidence Matrix (placed at top of Tab 1, visible by default)
    ql = value_model.get("question_ledger") or {}
    ql_card_html = ""
    if ql.get("status") == "assessed" and ql.get("items"):
        st_meta = (
            {
                "supported": ("Supported", "wt-pill-ok"),
                "partial": ("Partial", "wt-pill-warn"),
                "unsupported": ("Unsupported", "wt-pill-err"),
                "overclaimed": ("Overclaimed", "wt-pill-err"),
            }
            if is_en else
            {
                "supported": ("已支撑", "wt-pill-ok"),
                "partial": ("部分支撑", "wt-pill-warn"),
                "unsupported": ("证据不足", "wt-pill-err"),
                "overclaimed": ("结论越界", "wt-pill-err"),
            }
        )
        tr_meta = (
            {
                "derivation": ("Redo Derivation", "wt-pill-blue"),
                "research": ("Add External Data", "wt-pill-warn"),
                "expression": ("Improve Expression", "wt-pill-ok"),
                "keep": ("Keep As Is", "wt-pill"),
            }
            if is_en else
            {
                "derivation": ("重做已有数据推导", "wt-pill-blue"),
                "research": ("补充外部数据/调研", "wt-pill-warn"),
                "expression": ("改善表达与入口", "wt-pill-ok"),
                "keep": ("保留即可", "wt-pill"),
            }
        )
        ql_rows = []
        for it in ql["items"]:
            st_lbl, st_cls = st_meta.get(it["support_status"], (it["support_status"], "wt-pill"))
            tr_lbl, tr_cls = tr_meta.get(it["action_track"], (it["action_track"], "wt-pill"))
            bl_html = f'<div class="wt-xs wt-muted" style="margin-top:3px">{"Baseline:" if is_en else "读者起点："} {_e(it["baseline"])}</div>' if it.get("baseline") else ""
            crit_tag = f'<span class="wt-pill" style="margin-right:4px">{"Key" if is_en else "关键"}</span>' if it.get("critical") else ""
            ev_parts = [f'<span class="wt-pill {st_cls}">{_e(st_lbl)}</span>']
            if it.get("evidence_quote"):
                v_mark = (" ✓" if it.get("quote_verified") is True else " ✗" if it.get("quote_verified") is False else "")
                ev_parts.append(f'<div class="wt-xs" style="margin-top:4px">“{_e(it["evidence_quote"])}”{v_mark}</div>')
            if it.get("missing_link"):
                ev_parts.append(f'<div class="wt-xs wt-muted" style="margin-top:3px"><strong>{"Gap:" if is_en else "缺口："}</strong>{_e(it["missing_link"])}</div>')
            if it.get("quote_note"):
                ev_parts.append(f'<div class="wt-xs wt-err" style="margin-top:3px">{_e(it["quote_note"])}</div>')
            next_parts = [f'<span class="wt-pill {tr_cls}">{_e(tr_lbl)}</span>']
            if it.get("next_step"):
                next_parts.append(f'<div class="wt-xs" style="margin-top:4px">{_e(it["next_step"])}</div>')
            ql_rows.append(
                f'<tr>'
                f'<td><div>{crit_tag}<strong>{_e(it["question"])}</strong></div>{bl_html}</td>'
                f'<td>{"".join(ev_parts)}</td>'
                f'<td>{"".join(next_parts)}</td>'
                f'</tr>'
            )
        cnts = ql.get("counts") or {}
        ql_summary_pills = []
        if cnts.get("overclaimed"):
            ql_summary_pills.append(f'<span class="wt-pill wt-pill-err">{"Overclaimed" if is_en else "结论越界"} {cnts["overclaimed"]}</span>')
        if cnts.get("unsupported"):
            ql_summary_pills.append(f'<span class="wt-pill wt-pill-err">{"Unsupported" if is_en else "证据不足"} {cnts["unsupported"]}</span>')
        if cnts.get("partial"):
            ql_summary_pills.append(f'<span class="wt-pill wt-pill-warn">{"Partial" if is_en else "部分支撑"} {cnts["partial"]}</span>')
        if cnts.get("supported"):
            ql_summary_pills.append(f'<span class="wt-pill wt-pill-ok">{"Supported" if is_en else "已支撑"} {cnts["supported"]}</span>')
        ql_card_html = (
            '<section id="question-ledger" class="wt-card-flush">'
            f'<div class="wt-card-hd"><h3>{"Core Questions × Evidence Support" if is_en else "核心问题 × 证据支撑表（逐题定位缺口与归属）"}</h3>'
            f'<div class="wt-flex-wrap">{"".join(ql_summary_pills)}</div></div>'
            '<div class="wt-tbl-wrap"><table><thead><tr>'
            f'<th>{"Question & Reader Baseline" if is_en else "读者要回答的核心问题"}</th>'
            f'<th>{"What the Draft Supports" if is_en else "现稿支持到哪里"}</th>'
            f'<th>{"Next Step & Track" if is_en else "下一步（推导 / 调研 / 表达）"}</th>'
            f'</tr></thead><tbody>{"".join(ql_rows)}</tbody></table></div></section>'
        )

    tab1_body = (
        f'{rev_section_html}{ql_card_html}{rx_section_html}{roi_card_html}'
        if is_rev else
        f'{ql_card_html}{rw_mode_card_html}{guardrail_html}{rx_section_html}{roi_card_html}'
    )
    es_data = value_model.get("executive_summary") or {}
    has_rich_es = bool(es_data.get("core_issues") or es_data.get("top_actions"))
    if has_rich_es:
        exec_digest_html = _build_executive_digest(
            value_model, scan, revision_diff, rx_refs, lang=lang, show_actions=True,
        )
    elif is_rev or not opening_html:
        exec_digest_html = opening_html + _build_executive_digest(
            value_model, scan, revision_diff, rx_refs, lang=lang, show_actions=not opening_html,
        )
    else:
        exec_digest_html = opening_html
        keep = es_data.get("keep")
        if keep:
            keep_label = "Worth Keeping" if is_en else "值得保留"
            keep_txt = "；".join(keep) if isinstance(keep, list) else keep
            exec_digest_html += f'<div class="wt-sum-keep"><strong>{keep_label}</strong> {_e(keep_txt)}</div>'

    # ---- Layer 3 / Tab 2: Visual Formula Derivation + Filterable 22-Metric Ledger ----
    dry_pct = round(c["r_dry"] * 100.0, 1)
    fluff_pct_cur = round(max(0.0, 1.0 - c["r_dry"]) * 100.0, 1)
    is_v3_ladder = (s.get("content_model") == "nested_ladder_v3" or "C_facts_max" in s)
    wf_f = float(s.get("C_facts_max", 0.0))
    wr_f = float(s.get("C_reasoning_max", 0.0))
    wa_f = float(s.get("C_action_max", 0.0))
    c_lad_v = float(s.get("C_ladder", s["C_research"] + s["C_lean"] + s["C_rigor"] + s["C_decision"]))
    g_pur_v = float(s.get("G_purity", 1.0))
    g_tru_v = float(s.get("G_trust", 1.0))
    g_pur_pct = round(g_pur_v * 100.0, 1)
    g_tru_pct = round(g_tru_v * 100.0, 1)
    n_over_c = int(s.get("overclaimed_critical", 0))
    c_raw = (c_lad_v * g_pur_v) if ("G_purity" in s) else (c_lad_v - float(s["P_bloat"]))
    acc_cap = s.get("accuracy_cap", round(s["truth_gate"] * 100))
    acc_loss = round(float(s.get("accuracy_cap_loss", 0)), 1)
    over_cap = int(s.get("overclaim_cap", 100))
    over_loss = round(float(s.get("overclaim_cap_loss", 0)), 1)
    nest_drag = float(s.get("nesting_drag", 0.0))
    r1_g_pct = round(float(s.get("r_facts_gate", 1.0)) * 100.0)
    r2_g_pct = round(float(s.get("r_reasoning_gate", 1.0)) * 100.0)
    n_core_flaws = int(s.get("flaws_core", 0))
    n_fab_flaws = int(s.get("flaws_fabricated", 0))
    flaw_cap_tag_en = "fabricated" if n_fab_flaws >= 1 else f"{n_core_flaws} core"
    flaw_cap_tag_zh = "根基伪造" if n_fab_flaws >= 1 else f"{n_core_flaws} 条核心硬伤"
    c_unc = s.get("C_uncapped", s["C"])
    e_sum = s["E1"] + s["E2"] + s["E3"] + s["E4"]
    eff_wall = 0.0 if ex.get("exempt_wall_penalty") else r["E3"]["r_wall"]

    def _fstep_bar(title_txt, val_num, cap_num, unit, detail_txt):
        pct = max(0.0, min(100.0, round(val_num / cap_num * 100.0, 1))) if cap_num > 0 else 0.0
        return (
            '<div class="wt-fstep">'
            f'<div class="wt-fstep-hd"><strong>{title_txt}</strong><span class="wt-mono wt-bold">{val_num:g}{unit} <span class="wt-muted" style="font-weight:400">/ {cap_num:g}{unit}</span></span></div>'
            f'<div class="wt-bar-track"><div class="{_bar_fill_cls(pct)}" style="width:{pct}%"></div></div>'
            f'<div class="wt-fstep-sub">{detail_txt}</div>'
            '</div>'
        )

    w1, w2, w3, w4 = round(w["E1"] * 100), round(w["E2"] * 100), round(w["E3"] * 100), round(w["E4"] * 100)
    e_lin = float(s.get("E_linear", e_sum))
    e_bn_loss = float(s.get("E_bottleneck_loss", 0.0))
    e_bn_cap = float(s.get("E_bottleneck_cap", 100.0))
    e_ab_loss = float(s.get("E_abandon_loss", 0.0))
    dim_names_en = {"E1": "Entry", "E2": "Structure", "E3": "Layout", "E4": "Wording"}
    dim_names_zh = {"E1": "入口", "E2": "结构", "E3": "版面", "E4": "文字"}
    bn_dim_en = dim_names_en.get(s.get("E_min_dim", "E1"), "Weakest")
    bn_dim_zh = dim_names_zh.get(s.get("E_min_dim", "E1"), "最弱维度")
    def _active_terms(pairs):
        parts = []
        for lbl, k, is_ten in pairs:
            wt = float(cw.get(k, 0.0))
            if wt <= 0.0:
                continue
            val = float(0.0 if c.get(k) is None else c[k])
            if is_ten:
                parts.append(f"{lbl} {val:.1f}×{wt/10:g}")
            else:
                parts.append(f"{lbl} {val:.2f}×{wt:g}")
        return " + ".join(parts)

    def _fstep_bar_or_na(title_txt, val_num, cap_num, unit, detail_txt):
        if cap_num <= 0:
            na_msg = "N/A for this scenario (0 pts)" if is_en else "本场景不考核该模块（不计分）"
            return f'<div class="wt-fstep"><div class="wt-fstep-hd"><strong>{title_txt}</strong><span class="wt-pill">{na_msg}</span></div></div>'
        return _fstep_bar(title_txt, val_num, round(cap_num, 1), unit, detail_txt)

    if is_en:
        fl_tag_en = f' · Left-Edge {s["E_f_left_edge"]:g}%' if s.get("E_f_left_edge") is not None else ""
        if s.get("readability_model") in ("causal_dynamic_cd_v32", "causal_fpattern_v31") or "E_decode" in s:
            al_pct = round(float(s.get("E_alpha", 0.22)) * 100)
            gs_v = float(s.get("E_gamma_stay", 1.0))
            gcd_v = float(s.get("E_gamma_cd", 1.0))
            stay_eff = s.get("E_skim_stay_eff", s.get("E_skim_stay", 0))
            stay_str = f"{s.get('E_skim_stay', 0):g}%^{gs_v:g}={stay_eff:g}%" if abs(gs_v - 1.0) > 0.005 else f"{s.get('E_skim_stay', 0):g}%"
            cd_str = f" → ({s.get('E_raw', s['E']):g}%)^{gcd_v:g} ≈ {s['E']}%" if abs(gcd_v - 1.0) > 0.005 else f" ≈ {s['E']}%"
            e_curve_note = (
                f"Top Bar {s.get('E_top', 0):g}% ({al_pct}% wt) + Skim & Stay {stay_str} "
                f"(Nav {s.get('E_nav', 0):g}% / Visual {s.get('E_vis', 0):g}%{fl_tag_en}) × Decode {s.get('E_decode', 0):g}%{cd_str}"
            )
        else:
            e_curve_note = f"Weighted {e_lin:.1f}%"
            if e_bn_loss > 0.05:
                e_curve_note += f" → Bottleneck Cap {e_bn_cap:.1f}% ({bn_dim_en} + 25pp)"
            if e_ab_loss > 0.05:
                e_curve_note += f" → 1.5-power abandonment {s['E']}%"
            else:
                e_curve_note += f" (≥90% plateau) ≈ {s['E']}%"
        t1_expr = _active_terms([("Coverage", "cov_req", False), ("Claims", "r_claim", False), ("Numbers", "r_numeric", False)])
        t2_expr = _active_terms([("Mechanism/Insight", "s_insight", True), ("Bounds", "r_boundary", False)])
        t3_expr = _active_terms(
            ([("Bounds", "r_boundary", False)] if s.get("scenario") == "execution" else [])
            + [("Judgment", "s_judgment", True), ("Actionability", "s_action", True)]
        )
        over_str_en = f" + {n_over_c} overclaim(×1.8)" if n_over_c > 0 else ""
        drag_str_en = f" (incl. -{nest_drag:.1f} lower-tier nesting drag)" if nest_drag > 0.05 else ""
        trust_loss_en = f" (-{round(acc_loss + over_loss, 1):g} pts trust decay)" if (acc_loss + over_loss) > 0.05 else ""
        c_steps = (
            _fstep_bar_or_na("1. Tier 1 · Facts & Data (Base)", s.get("C_facts", 0.0), wf_f, "", f'{t1_expr} · Base multiplier {r1_g_pct}% (≥90% full pass-through)')
            + _fstep_bar_or_na("2. Tier 2 · Mechanism & Bounds (× Base)", s.get("C_reasoning", 0.0), wr_f, "", f'{t2_expr} · × Base {r1_g_pct}% · Next-tier multiplier {r2_g_pct}%')
            + _fstep_bar_or_na("3. Tier 3 · Decisions & Action (× Lower Tiers)", s.get("C_action", 0.0), wa_f, "", f'{t3_expr} · × Lower tiers {round(r1_g_pct * r2_g_pct / 100)}%')
            + f'<div class="wt-fstep"><div class="wt-fstep-hd"><strong>4. SNR Purity &amp; Trust Decay (v3.3 3-Factor)</strong><span class="wt-mono">Purity ×{g_pur_pct:g}% (Substance {dry_pct:g}%, noise {s["P_bloat"]:g}) · Trust ×{g_tru_pct:g}% ({flaw_cap_tag_en}{over_str_en})</span></div></div>'
            + f'<div class="wt-fstep wt-fstep-hi"><div class="wt-fstep-hd"><strong>5. Content Score</strong><span class="wt-mono wt-bold">{s["C"]} / 100</span></div><div class="wt-fstep-sub">Ladder {c_lad_v:.1f}{drag_str_en} × Purity {g_pur_pct:g}% × Trust {g_tru_pct:g}% = {s["C"]}{trust_loss_en}</div></div>'
        )
        e_steps = (
            _fstep_bar("1. Entry", s["E1"], w1, "%", f'Lead {r["E1"]["lead_hit"]:.2f}×40% + Preview {r["E1"]["roadmap_preview"]:.2f}×32% + Headings {r["E1"]["heading_nav"]:.2f}×28%')
            + _fstep_bar("2. Structure", s["E2"], w2, "%", f'Uniformity {r["E2"]["r_uniform"]:.2f}×40% + Flow {r["E2"]["r_coherence"]:.2f}×40% + Focus {r["E2"]["r_one_job"]:.2f}×20%')
            + _fstep_bar("3. Layout", s["E3"], w3, "%", f'No-Wall {1-eff_wall:.2f}×36% + Anchors {r["E3"]["s_anchor"]:.2f}×24% + Density {r["E3"]["s_layout"]:.2f}×24% + Visuals {r["E3"]["s_page"]:.2f}×16%')
            + _fstep_bar("4. Wording", s["E4"], w4, "%", f'Examples {r["E4"]["r_example_sub"]:.2f}×30% + Clarity {r["E4"]["s_purity"]:.2f}×40% + Terms {r["E4"]["r_term"]:.2f}×30%')
            + f'<div class="wt-fstep wt-fstep-hi"><div class="wt-fstep-hd"><strong>5. Final Totals</strong><span class="wt-mono wt-bold">Final {s["V"]} · Word Tax -{s["tax"]}</span></div><div class="wt-fstep-sub">{e_curve_note} · Content {s["C"]} × {s["E"]}% ≈ {s["V"]}</div></div>'
        )
    else:
        fl_tag_zh = f' · 左缘前置 {s["E_f_left_edge"]:g}%' if s.get("E_f_left_edge") is not None else ""
        if s.get("readability_model") in ("causal_dynamic_cd_v32", "causal_fpattern_v31") or "E_decode" in s:
            al_pct = round(float(s.get("E_alpha", 0.22)) * 100)
            gs_v = float(s.get("E_gamma_stay", 1.0))
            gcd_v = float(s.get("E_gamma_cd", 1.0))
            stay_eff = s.get("E_skim_stay_eff", s.get("E_skim_stay", 0))
            stay_str = f"{s.get('E_skim_stay', 0):g}%^{gs_v:g}={stay_eff:g}%" if abs(gs_v - 1.0) > 0.005 else f"{s.get('E_skim_stay', 0):g}%"
            cd_str = f" → ({s.get('E_raw', s['E']):g}%)^{gcd_v:g} ≈ {s['E']}%" if abs(gcd_v - 1.0) > 0.005 else f" ≈ {s['E']}%"
            e_curve_note = (
                f"首屏直达 {s.get('E_top', 0):g}%（占 {al_pct}%）+ 跳读留存 {stay_str}"
                f"（寻路 {s.get('E_nav', 0):g}% / 视觉 {s.get('E_vis', 0):g}%{fl_tag_zh}）× 节内解码 {s.get('E_decode', 0):g}%{cd_str}"
            )
        else:
            e_curve_note = f"四维加权 {e_lin:.1f}%"
            if e_bn_loss > 0.05:
                e_curve_note += f" → 短板封顶 {e_bn_cap:.1f}%（{bn_dim_zh} + 25%）"
            if e_ab_loss > 0.05:
                e_curve_note += f" → 1.5 次方弃读折算得读懂率 {s['E']}%"
            else:
                e_curve_note += f"（≥90% 免加速折损）≈ 读懂率 {s['E']}%"
        t1_expr = _active_terms([("必答覆盖", "cov_req", False), ("出处支持", "r_claim", False), ("数字闭合", "r_numeric", False)])
        t2_expr = _active_terms([("机制深度", "s_insight", True), ("推理边界", "r_boundary", False)])
        t3_expr = _active_terms(
            ([("异常边界", "r_boundary", False)] if s.get("scenario") == "execution" else [])
            + [("判断取舍", "s_judgment", True), ("可执行性", "s_action", True)]
        )
        over_str_zh = f" + 越界 {n_over_c} 条(×1.8)" if n_over_c > 0 else ""
        drag_str_zh = f"（含下层传导折损 −{nest_drag:.1f}）" if nest_drag > 0.05 else ""
        trust_loss_zh = f"（可信度衰减 −{round(acc_loss + over_loss, 1):g} 分）" if (acc_loss + over_loss) > 0.05 else ""
        c_steps = (
            _fstep_bar_or_na("① 第 1 阶 · 事实层（信息增量与可靠）", s.get("C_facts", 0.0), wf_f, " 分", f'{t1_expr} · 底座放行系数 {r1_g_pct}%（≥90% 满额放行）')
            + _fstep_bar_or_na("② 第 2 阶 · 机制层（推理增量与边界）", s.get("C_reasoning", 0.0), wr_f, " 分", f'{t2_expr} · 乘底座 {r1_g_pct}% · 传导至行动层 {r2_g_pct}%')
            + _fstep_bar_or_na("③ 第 3 阶 · 行动层（取舍与执行落地）", s.get("C_action", 0.0), wa_f, " 分", f'{t3_expr} · 乘下层传导 {round(r1_g_pct * r2_g_pct / 100)}%')
            + f'<div class="wt-fstep"><div class="wt-fstep-hd"><strong>④ 信噪比纯度与可信度衰减（v3.3 三因子）</strong><span class="wt-mono">纯度留存 ×{g_pur_pct:g}%（干货 {dry_pct:g}%，噪声 {s["P_bloat"]:g}）· 可信度 ×{g_tru_pct:g}%（{flaw_cap_tag_zh}{over_str_zh}）</span></div></div>'
            + f'<div class="wt-fstep wt-fstep-hi"><div class="wt-fstep-hd"><strong>⑤ 内容分汇总</strong><span class="wt-mono wt-bold">{s["C"]} / 100</span></div><div class="wt-fstep-sub">三阶底座 {c_lad_v:.1f}{drag_str_zh} × 纯度 {g_pur_pct:g}% × 可信度 {g_tru_pct:g}% = {s["C"]}{trust_loss_zh}</div></div>'
        )
        e_steps = (
            _fstep_bar("① 入口", s["E1"], w1, "%", f'开头结论 {r["E1"]["lead_hit"]:.2f}×40% + 结构导览 {r["E1"]["roadmap_preview"]:.2f}×32% + 目录跳读 {r["E1"]["heading_nav"]:.2f}×28%')
            + _fstep_bar("② 结构", s["E2"], w2, "%", f'格式统一 {r["E2"]["r_uniform"]:.2f}×40% + 逻辑连贯 {r["E2"]["r_coherence"]:.2f}×40% + 一节一事 {r["E2"]["r_one_job"]:.2f}×20%')
            + _fstep_bar("③ 版面", s["E3"], w3, "%", f'无文字墙 {1-eff_wall:.2f}×36% + 视觉锚点 {r["E3"]["s_anchor"]:.2f}×24% + 版面密度 {r["E3"]["s_layout"]:.2f}×24% + 图表实页 {r["E3"]["s_page"]:.2f}×16%')
            + _fstep_bar("④ 文字", s["E4"], w4, "%", f'例子从属 {r["E4"]["r_example_sub"]:.2f}×30% + 句式流畅度 {r["E4"]["s_purity"]:.2f}×40% + 术语易懂 {r["E4"]["r_term"]:.2f}×30%')
            + f'<div class="wt-fstep wt-fstep-hi"><div class="wt-fstep-hd"><strong>⑤ 总账汇总</strong><span class="wt-mono wt-bold">实际得分 {s["V"]} · 表达税 −{s["tax"]}</span></div><div class="wt-fstep-sub">{e_curve_note} · 内容分 {s["C"]} × 读懂率 {s["E"]}% ≈ {s["V"]}</div></div>'
        )

    ledger_data = _metric_rows_data(value_model, scan, lang=lang)
    err_cnt = sum(1 for x in ledger_data if x["health"] == "err")
    bottleneck_mode = "err" if err_cnt > 0 else "warn"
    bottleneck_cnt = err_cnt if err_cnt > 0 else sum(1 for x in ledger_data if x["health"] == "warn")
    ledger_json = json.dumps(ledger_data, ensure_ascii=False).replace("</", "<\\/")

    # ---- Layer 3 / Tab 3: Core + Routed Domain Probes + Probe-to-Cap Audit + Layout Scan ----
    probe_tag_map = (
        {
            "delete_impact": "Trim Test",
            "non_obvious": "Insight Value",
            "boundary_counterexample": "Bounds & Claims",
            "reader_bottleneck": "Reader Friction",
            "denominator_baseline": "Domain · Denominator",
            "tradeoff_failure_mode": "Domain · Tradeoffs",
            "subject_swap_test": "Domain · Subject Swap",
        } if is_en else {
            "delete_impact": "干货纯度",
            "non_obvious": "洞见增量",
            "boundary_counterexample": "依据与边界",
            "reader_bottleneck": "读者断点",
            "denominator_baseline": "垂类 · 分母与基线",
            "tradeoff_failure_mode": "垂类 · 取舍与失败",
            "subject_swap_test": "垂类 · 换主语测试",
        }
    )
    verdict_badge_map = {
        "pass": ("PASS" if is_en else "通过", "wt-pill-ok"),
        "partial": ("PARTIAL" if is_en else "局部缺口", "wt-pill-warn"),
        "fail": ("FAIL" if is_en else "未通过", "wt-pill-bad"),
    }
    def _render_probe_card(p):
        v = str(p.get("verdict") or "").strip().lower()
        v_html = ""
        if v in verdict_badge_map:
            vlbl, vcls = verdict_badge_map[v]
            v_html = f'<span class="wt-pill {vcls}" style="margin-right:6px">{_e(vlbl)}</span>'
        evs = p.get("evidence") or []
        ev_items = []
        for ev in evs[:3]:
            q = ev if isinstance(ev, str) else (ev.get("quote") or ev.get("text") or "") if isinstance(ev, dict) else ""
            if q and str(q).strip():
                ev_items.append(f'<li><code>{_e(str(q).strip()[:120])}</code></li>')
        ev_html = (f'<ul class="wt-list wt-xs" style="margin-top:6px">{"".join(ev_items)}</ul>' if ev_items else "")
        return (
            '<div class="wt-card wt-stack-xs">'
            f'<div class="wt-flex-between"><h3>{_e(p["question"])}</h3>'
            f'<div>{v_html}<span class="wt-pill">{_e(probe_tag_map.get(p.get("id", ""), p.get("id", "")))}</span></div></div>'
            f'<div class="wt-sm">{_render_scannable_html(p["finding"], muted=False)}</div>'
            f'{ev_html}</div>'
        )
    probe_cards = "".join(_render_probe_card(p) for p in (value_model.get("probes") or []))
    dis_probes = value_model.get("disabled_probes") or []
    dis_probes_html = ""
    if dis_probes:
        dp_lis = "".join(
            f'<li><strong>{_e(dp["question"])}</strong> — {_e(dp["reason"])}</li>'
            for dp in dis_probes
        )
        dp_title = "Scenario-Disabled Probes (Not Applicable)" if is_en else "本场景已关闭的探针（不适用）"
        dis_probes_html = (
            f'<div class="wt-card wt-stack-xs" style="background:#f8fafc;border-style:dashed">'
            f'<div class="wt-xs wt-bold wt-muted">{dp_title}</div><ul class="wt-list wt-xs wt-muted">{dp_lis}</ul></div>'
        )
    pa_obj = value_model.get("probe_audit") or {}
    caps_applied = pa_obj.get("caps_applied") or []
    compound_caps = pa_obj.get("compound_caps_applied") or []
    tg_adv = pa_obj.get("truth_gate_advisory") or ""
    probe_caps_html = ""
    ablation_obj = pa_obj.get("ablation")
    ablation_html = ""
    if isinstance(ablation_obj, dict):
        fluff_pct = round(float(ablation_obj.get("confirmed_fluff_ratio") or 0.0) * 100, 1)
        emp_cap_pct = round(float(ablation_obj.get("empirical_r_dry_cap") or 1.0) * 100, 1)
        blocks_str = "、".join(ablation_obj.get("confirmed_fluff_blocks") or []) or ("None" if is_en else "无（全部实质内容保留）")
        ab_title = "Counterfactual Deletion Ablation (Verified)" if is_en else "反事实盲测抽删实证"
        ab_body = (
            f'Confirmed fluff blocks: <strong>{_e(blocks_str)}</strong> ({ablation_obj.get("confirmed_fluff_chars", 0)} chars, <strong>{fluff_pct}%</strong> of visible text) · '
            f'Empirical Substance Ratio ceiling: <strong>&le; {emp_cap_pct}%</strong>'
            if is_en else
            f'实锤注水块：<strong>{_e(blocks_str)}</strong>（共 {ablation_obj.get("confirmed_fluff_chars", 0)} 字，占可见正文 <strong>{fluff_pct}%</strong>）· '
            f'盲测反推干货占比上限：<strong>&le; {emp_cap_pct}%</strong>'
        )
        ablation_html = (
            f'<div class="wt-card wt-stack-xs" style="border-left:4px solid #1d6368;background:#f2f8f9">'
            f'<h3>{_e(ab_title)}</h3><p class="wt-sm">{ab_body}</p></div>'
        )
    if caps_applied or compound_caps or tg_adv:
        probe_name_map = (
            {
                "delete_impact": "Trim Test",
                "non_obvious": "Insight Value",
                "boundary_counterexample": "Bounds & Claims",
                "reader_bottleneck": "Reader Friction",
                "denominator_baseline": "Denominator & Baseline",
                "tradeoff_failure_mode": "Tradeoffs & Rollback",
                "subject_swap_test": "Subject Swap Test",
                "counterfactual_ablation": "Blind Deletion Ablation",
            }
            if is_en else
            {
                "delete_impact": "删掉会怎样？",
                "non_obvious": "是不是正确的废话？",
                "boundary_counterexample": "边界、口径、反例呢？",
                "reader_bottleneck": "读者读完卡在哪一步？",
                "denominator_baseline": "分母与基线探针",
                "tradeoff_failure_mode": "取舍与失败模式探针",
                "subject_swap_test": "换主语测试",
                "counterfactual_ablation": "反事实盲测抽删",
            }
        )
        rule_name_map = (
            {
                "dual_rigor_fail": "Dual Rigor Cap",
                "empty_fluff_combo": "Empty Fluff Cap",
                "multi_core_fail_2": "2+ Core Fails Cap",
                "multi_core_fail_3": "3+ Core Fails Cap",
            }
            if is_en else
            {
                "dual_rigor_fail": "双严谨探针联动",
                "empty_fluff_combo": "空洞注水联动",
                "multi_core_fail_2": "双核心探针联动",
                "multi_core_fail_3": "三核心探针联动",
            }
        )
        target_name_map = (
            {
                "content.r_dry": ("Substance Ratio", "pct"),
                "content.s_insight": ("Insight Depth", "ten"),
                "content.r_boundary": ("Boundary Honesty", "pct"),
                "content.r_numeric": ("Number Accuracy", "pct"),
                "content.s_action": ("Actionability", "ten"),
                "content.s_judgment": ("Judgment Clarity", "ten"),
                "readability.E1.lead_hit": ("Opening · Conclusion First", "pct"),
                "scores.C_rigor": (f"Data & Scope Rigor (/{rig_max_i})", "raw"),
                "scores.C_research": (f"Research Value (/{res_max_i})", "raw"),
                "scores.C": ("Content Score (/100)", "pts"),
                "scores.V": ("Final Score (/100)", "pts"),
            }
            if is_en else
            {
                "content.r_dry": ("干货占比", "pct"),
                "content.s_insight": ("启发深度（满分 10）", "ten"),
                "content.r_boundary": ("边界诚实度", "pct"),
                "content.r_numeric": ("数字闭合率", "pct"),
                "content.s_action": ("可执行性（满分 10）", "ten"),
                "content.s_judgment": ("判断明确度（满分 10）", "ten"),
                "readability.E1.lead_hit": ("入口 · 开头结论", "pct"),
                "scores.C_rigor": (f"严谨自洽分（满分 {rig_max_i}）", "raw"),
                "scores.C_research": (f"研究价值（满分 {res_max_i}）", "raw"),
                "scores.C": ("内容总分", "pts"),
                "scores.V": ("实际得分", "pts"),
            }
        )
        verdict_txt = (
            {"fail": "Failed", "partial": "Partial", "pass": "Pass"}
            if is_en else
            {"fail": "未通过", "partial": "部分达标", "pass": "通过"}
        )
        def _fmt_cap_val(v, kind):
            fv = float(v)
            if kind == "pct":
                return f"{round(fv * 100, 1):g}%"
            if kind == "pts":
                return f"{int(round(fv))} {'pts' if is_en else '分'}"
            return f"{fv:g}"
        def _cap_li(c):
            t_label, t_kind = target_name_map.get(c["target"], (c["target"], "raw"))
            p_label = probe_name_map.get(c["probe_id"], c["probe_id"])
            v_label = verdict_txt.get(c.get("verdict", ""), c.get("verdict", ""))
            return (
                f'<li><strong>{_e(p_label)}</strong>（{_e(v_label)}）→ <strong>{_e(t_label)}</strong>：'
                f'{_e(_fmt_cap_val(c["raw_value"], t_kind))} → <strong>{_e(_fmt_cap_val(c["capped_value"], t_kind))}</strong> · {_e(c["reason"])}</li>'
            )
        def _comp_li(c):
            t_label, t_kind = target_name_map.get(c["target"], (c["target"], "raw"))
            r_label = rule_name_map.get(c["rule_id"], c["rule_id"])
            prefix = "Compound Cap" if is_en else "联动重罚"
            return (
                f'<li><strong>[{prefix} · {_e(r_label)}]</strong> → <strong>{_e(t_label)}</strong>：'
                f'{_e(_fmt_cap_val(c["raw_value"], t_kind))} → <strong>{_e(_fmt_cap_val(c["capped_value"], t_kind))}</strong> · {_e(c["reason"])}</li>'
            )
        cap_lis = "".join(_cap_li(c) for c in caps_applied)
        comp_lis = "".join(_comp_li(c) for c in compound_caps)
        tg_li = (f'<li style="color:#9a5c14"><strong>{"Accuracy Gate Review" if is_en else "事实硬伤系数复核提醒"}</strong> · {_e(tg_adv)}</li>' if tg_adv else "")
        total_caps = len(caps_applied) + len(compound_caps)
        cap_title = (
            f'Probe Hard Ceilings Applied ({total_caps})'
            if is_en else
            f'探针硬封顶已触发（共 {total_caps} 项：单项封顶 {len(caps_applied)} + 联动重罚 {len(compound_caps)}）'
        )
        probe_caps_html = (
            f'<div class="wt-card wt-stack-xs" style="border-left:4px solid #b53830;background:#fdf6f5">'
            f'<h3>{_e(cap_title)}</h3><ul class="wt-list wt-sm">{comp_lis}{cap_lis}{tg_li}</ul></div>'
        )
    if ablation_html:
        probe_caps_html = ablation_html + probe_caps_html
    d = (scan or {}).get("density") or {}
    alerts_list = density_alerts if density_alerts is not None else (d.get("alerts") or [])
    advisories_list = density_advisories if density_advisories is not None else (d.get("advisories") or [])
    wall_blocks = (scan or {}).get("wall_blocks") or []
    kind_map = (
        {"list_item": "List item", "prose": "Prose block"}
        if is_en else {"list_item": "超长列表项", "prose": "超长段落"}
    )
    wall_sorted = sorted(wall_blocks, key=lambda wb: -int(wb.get("chars", 0)))
    def _wb_li(wb):
        return f'<li><span class="wt-pill wt-pill-warn" style="margin-right:6px">{_e(kind_map.get(wb["kind"], wb["kind"]))} · {wb["chars"]} {"chars" if is_en else "字"}</span>{_e(wb["preview"])}</li>'
    walls_head_li = "".join(_wb_li(wb) for wb in wall_sorted[:8])
    walls_more_html = ""
    if len(wall_sorted) > 8:
        rest_li = "".join(_wb_li(wb) for wb in wall_sorted[8:])
        more_lbl = f'Show remaining {len(wall_sorted) - 8} wall blocks' if is_en else f'展开其余 {len(wall_sorted) - 8} 块文字墙明细'
        walls_more_html = f'<details class="wt-details"><summary>{more_lbl}</summary><ul class="wt-list">{rest_li}</ul></details>'
    walls_li = walls_head_li
    d_alerts_li = "".join(f'<li>{_e(a)}</li>' for a in alerts_list)
    d_adv_li = "".join(f'<li>{_e(a)}</li>' for a in advisories_list)
    bold_pct_num = round((scan or {}).get("rho_bold", 0) * 100, 1)
    bold_cls = "wt-ok" if 5.0 <= bold_pct_num <= 28.0 else "wt-warn"
    tbl_avg_num = float(d.get("table_cell_avg_chars", 0) or 0)
    tbl_cls = "wt-ok" if tbl_avg_num <= 20 else "wt-warn" if tbl_avg_num <= 45 else "wt-err"
    r_wall_pct = round((scan or {}).get("r_wall", 0) * 100, 2)
    wall_cls = "wt-ok" if r_wall_pct == 0 else "wt-warn" if r_wall_pct <= 15 else "wt-err"
    unbroken_num = int(d.get("max_unbroken_text_chars", 0) or 0)
    unbroken_lim = int(d.get("text_fatigue_limit", 1200) or 1200)
    unbroken_cls = "wt-err" if d.get("text_fatigue_alert") else ("wt-warn" if unbroken_num > int(unbroken_lim * 0.85) and not d.get("pacing_exempt") else "wt-ok")
    unbroken_sub = (
        ("Exempt by profile" if is_en else "当前文体豁免疲劳检查")
        if d.get("pacing_exempt") else
        (f'Limit <= {unbroken_lim:,} chars' if is_en else f'阈值 ≤ {unbroken_lim:,} 字')
    )

    fs_chars = d.get("first_screen_chars", d.get("pre_h1_chars", 0))
    fs_src = d.get("first_screen_source", "pre_h1")
    fs_sec = str(d.get("first_screen_section") or "")
    fs_lim = d.get("first_screen_limit", 280)
    fs_over = bool(d.get("first_screen_over_limit", d.get("pre_h1_over_limit")))
    lead_n = (scan or {}).get("lead_chars", 0)
    if fs_src == "opening_section":
        sec_short = (fs_sec[:8] + "…") if len(fs_sec) > 9 else fs_sec
        fs_sub = (
            f'"{sec_short}" <= {fs_lim:,} · Lead {lead_n}' if is_en
            else f'摘要节「{sec_short}」≤ {fs_lim:,} 字 · 首段 {lead_n} 字'
        )
    elif fs_src == "lead":
        fs_sub = (
            f'Direct entry · Lead <= {fs_lim:,}' if is_en
            else f'直入正文 · 首段阈值 ≤ {fs_lim:,} 字'
        )
    else:
        fs_sub = (
            f'Pre-H1 <= {fs_lim:,} · Lead {lead_n}' if is_en
            else f'首章前导语 ≤ {fs_lim:,} 字 · 首段 {lead_n} 字'
        )

    scan_card_html = (
        '<section id="scannability" class="wt-card wt-stack-sm">'
        f'<div class="wt-flex-between"><h2>{"Static Reading Load & Visual Pacing Audit" if is_en else "静态阅读负担与视觉换气体检"}</h2>'
        f'<span class="wt-pill {"wt-pill-ok" if not alerts_list else "wt-pill-warn"}">{len(alerts_list)} {"Alerts" if is_en else "条告警"}</span></div>'
        '<div class="wt-grid-4">'
        f'<div class="wt-kpi"><div class="wt-kpi-label">{"Text Wall Rate" if is_en else "文字墙率"}</div><div class="wt-kpi-row"><span class="wt-kpi-num {wall_cls}" style="font-size:22px">{r_wall_pct}%</span></div><div class="wt-kpi-sub">{(scan or {}).get("wall_chars", 0)} / {total_chars} {"chars" if is_en else "字"}</div></div>'
        f'<div class="wt-kpi"><div class="wt-kpi-label">{"Max Unbroken Text" if is_en else "最长连续纯文本"}</div><div class="wt-kpi-row"><span class="wt-kpi-num {unbroken_cls}" style="font-size:22px">{unbroken_num:,}</span></div><div class="wt-kpi-sub">{unbroken_sub}</div></div>'
        f'<div class="wt-kpi"><div class="wt-kpi-label">{"Visual Anchors (Bold)" if is_en else "视觉锚点（加粗密度）"}</div><div class="wt-kpi-row"><span class="wt-kpi-num {bold_cls}" style="font-size:22px">{bold_pct_num}%</span></div><div class="wt-kpi-sub">{"Healthy band 5%–28%" if is_en else "健康区间 5%–28%"}</div></div>'
        f'<div class="wt-kpi"><div class="wt-kpi-label">{"First Screen / Opening" if is_en else "首屏 / 开篇导语"}</div><div class="wt-kpi-row"><span class="wt-kpi-num {"wt-err" if fs_over else "wt-ok"}" style="font-size:22px">{fs_chars:,}</span></div><div class="wt-kpi-sub">{_e(fs_sub)}</div></div>'
        f'<div class="wt-kpi"><div class="wt-kpi-label">{"Table Cell Avg" if is_en else "表格均格字数"}</div><div class="wt-kpi-row"><span class="wt-kpi-num {tbl_cls}" style="font-size:22px">{d.get("table_cell_avg_chars", 0)}</span></div><div class="wt-kpi-sub">{d.get("table_count", 0)} {"tables · threshold <= 20" if is_en else "张表 · 阈值 ≤ 20 字"}</div></div>'
        '</div>'
        + (f'<div class="wt-subbox wt-subbox-warn"><div class="wt-rx-lbl wt-warn">{"Density Alerts" if is_en else "版面密度告警"}</div><ul class="wt-list">{d_alerts_li}</ul></div>'
           if d_alerts_li else f'<p class="wt-xs wt-ok wt-bold">{"Zero density alerts triggered." if is_en else "未触发任何首屏、表格、标题或连续文字疲劳告警。"}</p>')
        + (f'<div class="wt-subbox wt-subbox-info"><div class="wt-rx-lbl wt-blue">{"Visual Pacing Advisory (Optional)" if is_en else "长文视觉换气建议（选做 · 不强扣分）"}</div><ul class="wt-list">{d_adv_li}</ul></div>'
           if d_adv_li else '')
        + (f'<div class="wt-subbox"><div class="wt-rx-lbl wt-muted">{"Detected Text Wall Blocks" if is_en else "命中文字墙明细"} ({len(wall_blocks)}{(" · Top 8 longest shown" if is_en else " · 按长度展示前 8 块") if len(wall_blocks) > 8 else ""})</div><ul class="wt-list">{walls_li}</ul>{walls_more_html}</div>'
           if walls_li else f'<p class="wt-xs wt-muted">{"No prose or list-item text walls detected." if is_en else "未检出超长连续段落文字墙或超长列表项。"}</p>')
        + '</section>'
    )

    visual_checks = value_model.get("visual_checks") or []
    visual_html = ""
    if visual_checks:
        def _v_tier(status_text: str) -> str:
            low = str(status_text).strip().lower()
            if any(k in low for k in ("fail", "未通过", "不通过", "error", "缺", "断层")):
                return "err"
            if any(k in low for k in ("warn", "部分", "需", "注意", "caution")):
                return "warn"
            return "ok"
        v_counts = {"err": 0, "warn": 0, "ok": 0}
        v_rows_parts = []
        for v in visual_checks:
            tier = _v_tier(v.get("status", ""))
            v_counts[tier] += 1
            v_rows_parts.append(
                f'<tr><td class="wt-bold" style="color:var(--wt-ink)">{_e(v.get("asset", ""))}</td>'
                f'<td>{_render_scannable_html(v.get("summary", ""), muted=False)}</td>'
                f'<td class="wt-nowrap"><span class="wt-pill wt-pill-{tier}">{_e(v.get("status", ""))}</span></td></tr>'
            )
        v_summary_pills = []
        if v_counts["err"]:
            v_summary_pills.append(f'<span class="wt-pill wt-pill-err">{"Failed " if is_en else "未通过 "}{v_counts["err"]}</span>')
        if v_counts["warn"]:
            v_summary_pills.append(f'<span class="wt-pill wt-pill-warn">{"Partial " if is_en else "部分通过 "}{v_counts["warn"]}</span>')
        if v_counts["ok"]:
            v_summary_pills.append(f'<span class="wt-pill wt-pill-ok">{"Passed " if is_en else "通过 "}{v_counts["ok"]}</span>')
        visual_html = (
            '<div class="wt-card-flush">'
            f'<div class="wt-card-hd"><h3>{"Embedded Visual Assets · 4-Point Audit" if is_en else "内嵌视觉素材 · 单图 4 项快检"}</h3>'
            f'<div class="wt-flex-wrap">{"".join(v_summary_pills)}</div></div>'
            f'<div class="wt-tbl-wrap"><table><thead><tr><th>{"Asset" if is_en else "素材位置"}</th><th>{"Inspection Notes" if is_en else "检查内容"}</th><th>{"Result" if is_en else "结果"}</th></tr></thead><tbody>{"".join(v_rows_parts)}</tbody></table></div></div>'
        )

    # ---- Layer 3 / Tab 4: Context Routing & Honest Scope Limits ----
    lenses_html = lenses_mod.render_lenses_html(lens_report, lang=lang) if (lens_report and lenses_mod) else ""
    scope_limits = value_model.get("scope_limits") or (
        [
            "Lite static estimate: Readability Rate is modeled from draft features without an independent blind-reader pass; use Strict mode for formal reader-outcome sign-off.",
            "AI diagnostic pre-review does not replace real human reading tests or external fact-checking.",
            "Unbound external links and desktop/mobile line-wrapping geometry are outside this static scan scope.",
        ] if is_en else [
            "Lite 静态预估边界：读懂率按稿面特征静态估算，未进行独立盲读验收；正式对外交付如需真实阅读结果兜底，请切换 Strict 双盲模式。",
            "本次为 AI 辅助诊断预评，不代替真人阅读实验或跨系统事实核查。",
            "未授权抓取的外部链接与桌面/移动端真实折行几何不在本次静态扫描范围内。",
        ]
    )
    limits_li = "".join(f'<li>{_fmt_inline_lead(x)}</li>' for x in scope_limits)
    scope_card = (
        '<div class="wt-card wt-stack-xs">'
        f'<h2>{"Honest Scope & Untested Boundaries" if is_en else "评估范围与未测边界（诚实披露）"}</h2>'
        f'<ul class="wt-list">{limits_li}</ul></div>'
    )

    gate_sub = (
        ("Full Trust 100%" if is_en else "可信度 100%（无硬伤越界）")
        if g_tru_v >= 0.999 else
        (f'Trust ×{g_tru_pct:g}% ({flaw_cap_tag_en}{over_str_en})' if is_en else f'可信度 ×{g_tru_pct:g}%（{flaw_cap_tag_zh}{over_str_zh}）')
    )
    fluff_sub = (
        (f'Purity ×{g_pur_pct:g}%' if is_en else f'纯度留存 ×{g_pur_pct:g}%')
        if s["P_bloat"] > 0 else
        ("Purity 100%" if is_en else "纯度 100%（无注水）")
    )

    # Exact algebraic ceiling bar (v2.6 supports split locked-external vs editable existing-data derivation)
    ceilings_obj = value_model.get("ceilings") or {}
    is_split_ceil = (ceilings_obj.get("gap_mode") == "split")
    if is_split_ceil:
        ext_locked = float(ceilings_obj.get("locked_external_gap") or 0.0)
        deriv_ed = float(ceilings_obj.get("derivation_editable_gap") or 0.0)
        if is_en:
            ceiling_bar_html = (
                '<div class="wt-ceiling-bar">'
                f'<span class="wt-ceiling-step"><span class="wt-pill wt-pill-warn">External Data Gap -{ext_locked:g}</span>'
                f'<span>(locked) · Existing-Data Derivation +{deriv_ed:g} editable</span></span>'
                '<span class="wt-ceiling-arrow">→</span>'
                f'<span class="wt-ceiling-step"><span class="wt-pill" style="background:#25517a;color:#fff;border-color:#25517a">Rewrite Ceiling {rw_cap} / 100</span>'
                f'<span>(max achievable without new research: +{rw_gain} from {s["V"]})</span></span>'
                '</div>'
            )
        else:
            ceiling_bar_html = (
                '<div class="wt-ceiling-bar">'
                f'<span class="wt-ceiling-step"><span class="wt-pill wt-pill-warn">外部数据锁死 −{ext_locked:g} 分</span>'
                f'<span>（已有数据补推理可赚 +{deriv_ed:g} 分）</span></span>'
                '<span class="wt-ceiling-arrow">→</span>'
                f'<span class="wt-ceiling-step"><span class="wt-pill" style="background:#25517a;color:#fff;border-color:#25517a">当前改稿上限 {rw_cap} / 100 分</span>'
                f'<span>（不动外部调研、仅靠改稿与补推导最多从 {s["V"]} 提至 {rw_cap}，可赚 +{rw_gain}）</span></span>'
                '</div>'
            )
    elif is_en:
        ceiling_bar_html = (
            '<div class="wt-ceiling-bar">'
            f'<span class="wt-ceiling-step"><span class="wt-pill wt-pill-warn">Research Value {c_res_val:.1f} / {res_max_i}</span>'
            f'<span>(gap -{res_gap_val:g} -> hatched ceiling loss)</span></span>'
            '<span class="wt-ceiling-arrow">→</span>'
            f'<span class="wt-ceiling-step"><span class="wt-pill" style="background:#25517a;color:#fff;border-color:#25517a">Rewrite Ceiling {rw_cap} / 100</span>'
            f'<span>(max achievable by editing alone: +{rw_gain} from {s["V"]})</span></span>'
            '</div>'
        )
    else:
        ceiling_bar_html = (
            '<div class="wt-ceiling-bar">'
            f'<span class="wt-ceiling-step"><span class="wt-pill wt-pill-warn">研究价值 {c_res_val:.1f} / {res_max_i} 分</span>'
            f'<span>（缺口 −{res_gap_val:g}，图中斜纹锁死上限）</span></span>'
            '<span class="wt-ceiling-arrow">→</span>'
            f'<span class="wt-ceiling-step"><span class="wt-pill" style="background:#25517a;color:#fff;border-color:#25517a">当前改稿上限 {rw_cap} / 100 分</span>'
            f'<span>（不动研究、仅靠改稿最多从 {s["V"]} 提至 {rw_cap}，可赚 +{rw_gain}）</span></span>'
            '</div>'
        )

    # v2.7.0 Cognitive Transition Ladder strip + P0-1 verification status & evidence audit
    cg = value_model.get("cognitive_gain") or {}
    ladder_html = ""
    cg_pill_html = ""
    v_st_cg = cg.get("verification_status") or ("assessed" if cg.get("status") == "assessed" else "unverified_omitted")
    if cg.get("target_rung") not in (None, "N/A"):
        order = {"B": 0, "I": 1, "R": 2, "D": 3}
        reached = cg.get("reached_rung")
        declared = cg.get("declared_rung")
        target = cg.get("target_rung")
        r_idx = order.get(reached, -1)
        rung_specs = (
            [("B", "Baseline"), ("I", "Facts"), ("R", "Reasoning"), ("D", "Decision")]
            if is_en else
            [("B", "认知起点"), ("I", "事实层"), ("R", "归因层"), ("D", "决策层")]
        )
        name_map = dict(rung_specs)
        reached_lbl = name_map.get(reached, ("Unverified" if is_en else "未核验"))
        target_lbl = name_map.get(target, str(target))
        if v_st_cg == "unverified_omitted":
            cg_pill_html = f'<span class="wt-pill wt-pill-warn">{"Cognitive Ladder Unverified" if is_en else "认知阶梯未核验"}</span>'
        elif v_st_cg == "unknown_baseline":
            cg_pill_html = f'<span class="wt-pill wt-pill-warn">{"Unknown Baseline · Unverified" if is_en else "起点未知 · 阶梯未核验"}</span>'
        elif v_st_cg == "downgraded":
            cg_pill_html = f'<span class="wt-pill wt-pill-warn">{"Rung Downgraded" if is_en else "阶梯降级核定"}</span>'

        pills = []
        for idx_r, (code, label) in enumerate(rung_specs):
            if code == reached:
                cls = "wt-rung wt-rung-cur"
                suffix = (" · Verified" if is_en else " · 核定")
            elif r_idx >= 0 and idx_r < r_idx:
                cls = "wt-rung wt-rung-done"
                suffix = ""
            elif code == target:
                cls = "wt-rung wt-rung-tgt"
                suffix = (" · Target" if is_en else " · 目标")
            else:
                cls = "wt-rung"
                suffix = ""
            if idx_r > 0:
                pills.append('<span class="wt-ceiling-arrow">→</span>')
            pills.append(f'<span class="{cls}">{_e(label + suffix)}</span>')
        bl_src_lbl = (
            {"provided": "Provided", "inferred": "Default assumption", "unknown": "Unknown"}.get(cg.get("baseline_source", "inferred"), "Default assumption")
            if is_en else
            {"provided": "用户给定", "inferred": "默认假设", "unknown": "起点未知"}.get(cg.get("baseline_source", "inferred"), "默认假设")
        )
        bl_line = f'<div class="wt-xs wt-muted"><strong>{("Reader Baseline" if is_en else "读者起点")}（{_e(bl_src_lbl)}）：</strong>{_e(cg.get("baseline_assumption", ""))}</div>' if not is_en else f'<div class="wt-xs wt-muted"><strong>Reader Baseline ({_e(bl_src_lbl)}):</strong> {_e(cg.get("baseline_assumption", ""))}</div>'
        next_line = (
            f'<div class="wt-xs" style="color:var(--wt-ink)"><strong>{("Next Cognitive Step:" if is_en else "跨入下一阶缺口：")}</strong> {_e(cg["next_step_gap"])}</div>'
            if cg.get("next_step_gap") else ""
        )
        ev_audit = cg.get("evidence_audit") or {}
        dg_pills = "".join(
            f'<span class="wt-pill wt-pill-err">{_e(r_txt)}</span>'
            for r_txt in (ev_audit.get("downgrade_reasons") or [])
        )
        caps_li = "".join(
            f'<span class="wt-pill wt-pill-warn">{_e(cp["reason"])}</span>'
            for cp in (cg.get("caps_applied") or [])
        )
        unver_note = ""
        if v_st_cg == "unverified_omitted":
            unver_note = f'<div class="wt-xs wt-warn wt-bold">{"No cognitive transition record was submitted; conservative cap applies under Strategy B until grounded evidence or unknown baseline is declared." if is_en else "未提供认知跃迁与取证记录：已按策略 B 施加保守封顶；请补齐原文取证或显式声明起点未知。"}</div>'
        elif v_st_cg == "unknown_baseline":
            unver_note = f'<div class="wt-xs wt-muted">{"Reader baseline explicitly marked unknown: subjective cap exempted, but cognitive transition remains unverified." if is_en else "已显式声明读者起点未知：主观项封顶豁免，但本稿认知跃迁层级尚未核验。"}</div>'
        caps_line = f'<div class="wt-flex-wrap">{dg_pills}{caps_li}</div>' if (dg_pills or caps_li) else ""
        ev_dict = cg.get("evidence") or {}
        ev_details_html = ""
        if ev_dict:
            ev_labels = (
                [
                    ("mechanism_quote", "Mechanism Quote"),
                    ("alternative_ruled_out", "Alternative Ruled Out"),
                    ("decision_quote", "Decision Quote"),
                    ("alternative_option", "Alternative Option"),
                    ("reversal_condition", "Reversal Condition"),
                ]
                if is_en else
                [
                    ("mechanism_quote", "归因机制原句"),
                    ("alternative_ruled_out", "排除的替代解释"),
                    ("decision_quote", "决策取舍原句"),
                    ("alternative_option", "备选/放弃方案"),
                    ("reversal_condition", "改判/反转条件"),
                ]
            )
            ev_lis = "".join(
                f'<li><strong>{_e(lbl)}：</strong>{_e(ev_dict[k])}</li>' if not is_en else f'<li><strong>{_e(lbl)}:</strong> {_e(ev_dict[k])}</li>'
                for k, lbl in ev_labels if ev_dict.get(k)
            )
            if ev_lis:
                ev_details_html = (
                    f'<details class="wt-xs" style="margin-top:4px"><summary style="cursor:pointer;color:var(--wt-ink2);font-weight:600">'
                    f'{"Inspect Grounded Rung Evidence (Quotes & Reversal Criteria)" if is_en else "查看高阶取证依据（原文引句与改判条件）"}</summary>'
                    f'<ul class="wt-list" style="margin-top:4px">{ev_lis}</ul></details>'
                )
        hdr_status = (
            (f'Declared: {name_map.get(declared, declared)} -> Verified: {reached_lbl} · Target: {target_lbl}' if (ev_audit.get("downgraded") and declared) else f'Verified: {reached_lbl} · Target: {target_lbl}')
            if is_en else
            (f'原申报「{name_map.get(declared, declared)}」→ 核定「{reached_lbl}」 · 目标「{target_lbl}」' if (ev_audit.get("downgraded") and declared) else f'核定到达「{reached_lbl}」 · 目标「{target_lbl}」')
        )
        ladder_html = (
            '<div id="cognitive-ladder" class="wt-ladder-card">'
            f'<div class="wt-flex-between"><strong class="wt-sm">{"Cognitive Transition Ladder" if is_en else "认知跃迁阶梯（从读者起点到决策闭环）"}</strong>'
            f'<span class="wt-xs wt-muted">{_e(hdr_status)}</span></div>'
            f'<div class="wt-ladder-steps">{"".join(pills)}</div>'
            f'{unver_note}{bl_line}{next_line}{caps_line}{ev_details_html}'
            '</div>'
        )

    # v2.6.1 Lightweight 3-Tier Blind Spot-Check (header pill + blocked alert strip + full Q&A in Tab 3)
    spot_html = ""
    spot_pill_html = ""
    spot_alert_strip_html = ""
    if is_spot:
        st_ro = ro.get("status")
        spot_cls = "wt-spot-card wt-spot-blocked" if st_ro in ("blocked", "pending") else "wt-spot-card wt-spot-ok"
        spot_title = (
            f'Blind Spot-Check ({("Hold · Critical Failed" if st_ro == "blocked" else "Pending" if st_ro == "pending" else "All Critical Passed")} · Critical {ro["critical_met"]}/{ro["critical_total"]} · All {ro["met"]}/{ro["total"]})'
            if is_en else
            f'轻量三阶盲读抽查（{"暂缓发布 · 关键题未通过" if st_ro == "blocked" else "关键题待补" if st_ro == "pending" else "关键题全部通过"} · 关键题 {ro["critical_met"]}/{ro["critical_total"]} · 全部 {ro["met"]}/{ro["total"]}）'
        )
        pill_cls = "wt-pill-err" if st_ro == "blocked" else "wt-pill-warn" if st_ro == "pending" else "wt-pill-ok"
        pill_txt = (
            (f'Spot-Check Blocked ({ro["critical_met"]}/{ro["critical_total"]}) ↗' if st_ro == "blocked" else f'Spot-Check Pending ↗' if st_ro == "pending" else f'Spot-Check {ro["met"]}/{ro["total"]} Passed ↗')
            if is_en else
            (f'盲读拦阻（关键题 {ro["critical_met"]}/{ro["critical_total"]}）↗' if st_ro == "blocked" else f'盲读待补 ↗' if st_ro == "pending" else f'盲读抽查 {ro["met"]}/{ro["total"]} 通过 ↗')
        )
        spot_pill_html = f'<a href="#spot-check-panel" class="wt-pill {pill_cls} wt-spot-jump" style="text-decoration:none">{_e(pill_txt)}</a>'
        if st_ro in ("blocked", "pending"):
            strip_msg = (
                (f'Blind spot-check blocked release (critical {ro["critical_met"]}/{ro["critical_total"]} passed).' if st_ro == "blocked" else f'Blind spot-check incomplete (critical {ro["critical_met"]}/{ro["critical_total"]}).')
                if is_en else
                (f'盲读抽查触发暂缓发布（关键题仅过 {ro["critical_met"]}/{ro["critical_total"]}），请先修正读者答错的卡点。' if st_ro == "blocked" else f'盲读关键题尚未全部完成（{ro["critical_met"]}/{ro["critical_total"]}），暂不放行。')
            )
            strip_link = "Inspect Q&A in Tab 3 →" if is_en else "查看逐题盲读记录 →"
            spot_alert_strip_html = (
                f'<div id="spot-check-alert" class="wt-spot-card wt-spot-blocked" style="padding:10px 14px">'
                f'<div class="wt-flex-between"><span class="wt-sm wt-err wt-bold">{_e(strip_msg)}</span>'
                f'<a href="#spot-check-panel" class="wt-xs wt-spot-jump" style="color:var(--wt-err);font-weight:600">{_e(strip_link)}</a></div></div>'
            )
        tier_names = (
            {"I": "Fact Check", "R": "Condition Shift", "D": "Tradeoff Choice"}
            if is_en else
            {"I": "事实核对", "R": "换条件推演", "D": "取舍判断"}
        )
        status_names = (
            {"met": "Passed", "partial": "Partial", "failed": "Failed", "unassessed": "Pending"}
            if is_en else
            {"met": "通过", "partial": "部分通过", "failed": "未通过", "unassessed": "待抽查"}
        )
        spot_rows = []
        for it in ro.get("items") or []:
            st_i = it.get("status", "unassessed")
            st_cls = "wt-pill-ok" if st_i == "met" else "wt-pill-err" if st_i in ("failed", "partial") else "wt-pill-warn"
            tier_lbl = tier_names.get(it["tier"], it["tier"])
            st_lbl = status_names.get(st_i, st_i)
            crit_lbl = ("Critical" if is_en else "关键题") if it.get("critical") else ("Check" if is_en else "抽查")
            q_quote = (
                f'<div><strong>{"Reader Answer:" if is_en else "读者原答："}</strong> "{_e(it["quote"])}"</div>'
                if it.get("quote") else ""
            )
            q_rat = (
                f'<div class="wt-xs wt-muted">{_e(it["rationale"])}</div>'
                if it.get("rationale") else ""
            )
            spot_rows.append(
                f'<div class="wt-spot-row">'
                f'<div class="wt-flex-wrap" style="margin-bottom:4px"><span class="wt-pill {st_cls}">{_e(tier_lbl)} · {_e(st_lbl)}</span>'
                f'<span class="wt-pill">{_e(crit_lbl)}</span><strong>{_e(it["question"])}</strong></div>'
                f'{q_quote}{q_rat}</div>'
            )
        spot_html = (
            f'<div id="spot-check-panel" class="{spot_cls}">'
            f'<div class="wt-flex-between"><strong class="wt-sm">{_e(spot_title)}</strong></div>'
            f'{"".join(spot_rows)}</div>'
        )

    banner_title, banner_sub = _build_banner_verdict(value_model, scan, revision_diff, rx_refs, lang=lang)
    diag_label = str(diag.get("label") or "").strip()
    if diag_label:
        banner_opening_html = (
            f'<div class="wt-banner-title {verdict_cls}">{_e(diag_label)}</div>'
            + (f'<p class="wt-banner-lead">{_e(banner_title)}</p>' if (banner_title and banner_title != diag_label) else '')
        )
    else:
        banner_opening_html = f'<div class="wt-banner-title">{_e(banner_title)}</div>'
    html_lang = "en" if is_en else "zh-CN"
    doc = f'''<!DOCTYPE html>
<html lang="{html_lang}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="generator" content="WordTax v{value_model["version"]} Standard Template">
  <title>{_e(title)}</title>
  <style>{WT_TEMPLATE_CSS}{opening_css}</style>
</head>
<body>
  <div class="wt-shell wt-stack-lg">
    <header id="judgment" class="wt-stack-md">
      <div class="wt-flex-between">
        <div>
          <div class="wt-flex-wrap">{"".join(ctx_pills)}</div>
          <h1>{_e(title)}</h1>
        </div>
        <div class="wt-flex-wrap">
          <span class="wt-pill {band_pill_cls}">{_e(value_model["band_action"])}</span>
          {cg_pill_html}
          {spot_pill_html}
          {rw_mode_pill_html}
          {f'<span class="wt-pill wt-mono">{_e(k1k_txt)}</span>' if k1k_txt else ''}
        </div>
      </div>

      <div class="wt-banner {b_cls}">
        <div class="wt-kicker">{("Revision summary" if is_rev else "Assessment summary") if is_en else ("复评摘要" if is_rev else "评阅摘要")}</div>
        {banner_opening_html}
        {f'<p class="wt-banner-body">{_e(banner_sub)}</p>' if (banner_sub and not opening_html) else ''}
        {exec_digest_html}
      </div>

      {spot_alert_strip_html}

      <div class="wt-grid-4">
        <div class="wt-kpi">
          <div class="wt-kpi-label">{"Final Score" if is_en else "实际得分"}</div>
          <div class="wt-kpi-row"><span class="wt-kpi-num {v_num_cls}">{s["V"]}</span><span class="wt-xs wt-muted">/ 100</span>{v_delta}</div>
          <div class="wt-kpi-sub">{"Content" if is_en else "内容分"} {s["C"]} × {"Readability" if is_en else "读懂率"} {s["E"]}% · {"Rewrite Cap" if is_en else "改稿上限"} {rw_cap} · {("Surgical Target" if is_en else "手术可达")} {(f'<strong style="color:var(--wt-ok)">{int(s.get("surgical_target", max(int(s["V"]), round(int(s["C"])*0.92))))} (+{max(0, int(s.get("surgical_target", max(int(s["V"]), round(int(s["C"])*0.92)))) - int(s["V"]))})</strong>') if max(0, int(s.get("surgical_target", max(int(s["V"]), round(int(s["C"])*0.92)))) - int(s["V"])) >= 3 else int(s.get("surgical_target", max(int(s["V"]), round(int(s["C"])*0.92))))}</div>
        </div>
        <div class="wt-kpi">
          <div class="wt-kpi-label">{"Content Score (Max 100)" if is_en else "内容分（满分 100）"}</div>
          <div class="wt-kpi-row"><span class="wt-kpi-num">{s["C"]}</span><span class="wt-xs wt-muted">/ 100</span>{c_delta}</div>
          <div class="wt-kpi-sub">{(" · ".join(p for p in [f'{"Facts" if is_en else "事实层"} {s["C_facts"]:.1f}/{round(wf_f):g}' if wf_f > 0 else "", f'{"Mechanism" if is_en else "机制层"} {s["C_reasoning"]:.1f}/{round(wr_f):g}' if wr_f > 0 else "", f'{"Action" if is_en else "行动层"} {s["C_action"]:.1f}/{round(wa_f):g}' if wa_f > 0 else "", (f'{"Overclaim" if is_en else "越界封顶"} ≤{over_cap}' if over_cap < 100 else "")] if p))}</div>
        </div>
        <div class="wt-kpi">
          <div class="wt-kpi-label">{"Readability Rate (Max 100%)" if is_en else "读懂率（满分 100%）"}</div>
          <div class="wt-kpi-row"><span class="wt-kpi-num">{s["E"]}%</span>{e_delta}</div>
          <div class="wt-kpi-sub">{"Entry" if is_en else "入口"} {s["E1"]:.1f}/{w1}% · {"Struct" if is_en else "结构"} {s["E2"]:.1f}/{w2}% · {"Layout" if is_en else "版面"} {s["E3"]:.1f}/{w3}% · {"Word" if is_en else "文字"} {s["E4"]:.1f}/{w4}%</div>
        </div>
        <div class="{tax_card_cls}">
          <div class="wt-kpi-label">{"Word Tax (Content - Final)" if is_en else "表达税（内容分 − 实际得分）"}</div>
          <div class="wt-kpi-row"><span class="wt-kpi-num {tax_num_cls}">{"-" if is_en else "−"}{s["tax"]}</span><span class="wt-xs wt-muted">{"pts" if is_en else "分"}</span>{tax_delta}</div>
          <div class="wt-kpi-sub">{fluff_sub} · {gate_sub}</div>
        </div>
      </div>

      {ladder_html}

      <div class="wt-card wt-stack-xs">
        <div class="wt-flex-between">
          <h2>{"Full Score Waterfall · 100 -> Research Gap -> Rewrite Ceiling -> Content -> Final" if is_en else "全链路失分瀑布图 · 100 → 研究价值缺口（改稿上限）→ 内容打磨 → 表达税 → 实际得分"}</h2>
          <span class="wt-xs wt-muted">{_e(waterfall_note)}</span>
        </div>
        {ceiling_bar_html}
        {waterfall_svg}
        <div class="wt-legend">
          <span><i class="wt-lg-hatch"></i>{"Research Gap (Locked Ceiling)" if is_en else "研究缺口 · 锁死上限（斜纹）"}</span>
          <span><i class="wt-lg-dot" style="background:#25517a"></i>{"Rewrite Ceiling" if is_en else "当前改稿上限（钢蓝）"}</span>
          <span><i class="wt-lg-dot" style="background:#b53830"></i><i class="wt-lg-dot" style="background:#d46b5e"></i><i class="wt-lg-dot" style="background:#e8bab3"></i>{"Editable Losses: High >=7 / Med 4-6.9 / Low <4" if is_en else "可改失分轻重（深红 ≥7 / 柔红 4–6.9 / 浅粉 <4）"}</span>
          <span><i class="wt-lg-dot" style="background:#1e293b"></i><i class="wt-lg-dot" style="background:#1d6b48"></i>{"Final Score (<85 Ink / >=85 Sage)" if is_en else "实际得分（<85 深墨 / ≥85 森绿）"}</span>
        </div>
      </div>
    </header>

    <nav class="wt-tabs" role="tablist" aria-label="{"Report modules" if is_en else "报告模块"}">
      <button type="button" role="tab" aria-selected="true" data-tab="action" class="wt-tab-btn">{_e(tab1_label)}</button>
      <button type="button" role="tab" aria-selected="false" data-tab="audit" class="wt-tab-btn">{"2. Formula & 22-Metric Ledger" if is_en else "2. 算分推导与 22 项账本"}</button>
      <button type="button" role="tab" aria-selected="false" data-tab="probes" class="wt-tab-btn">{("3. Spot-Check, Probes & Layout Scan" if is_spot else "3. Applicable Probes & Layout Scan") if is_en else ("3. 盲读抽查、探针与版面体检" if is_spot else "3. 适用探针与版面体检")}</button>
      <button type="button" role="tab" aria-selected="false" data-tab="scope" class="wt-tab-btn">{"4. Routing & Scope Limits" if is_en else "4. 路由上下文与未测边界"}</button>
    </nav>

    <section id="panel-action" class="wt-panel wt-stack-md">
      {tab1_body}
    </section>

    <section id="panel-audit" class="wt-panel wt-stack-md" hidden>
      <div class="wt-grid-2">
        <div class="wt-card wt-card-content wt-stack-xs">
          <h2>{"Content Score Step-by-Step" if is_en else "内容分逐步推导（满分 100）"}</h2>
          {c_steps}
        </div>
        <div class="wt-card wt-card-expr wt-stack-xs">
          <h2>{"Readability Rate & Final Score Step-by-Step" if is_en else "读懂率与实际得分逐步推导"}</h2>
          {e_steps}
        </div>
      </div>
      <div class="wt-card-flush">
        <div class="wt-card-hd">
          <div>
            <h3>{"All 22 Underlying Factors · Definitions & Sources" if is_en else "全部 22 项底层指标：口径、真实来源与依据"}</h3>
            <p class="wt-xs wt-muted" style="margin-top:2px">{"2 Auto Formula · 7 Script + Review · 13 Semantic Probe" if is_en else "透明分层：2 项纯脚本直出 · 7 项脚本信号+折算 · 13 项纯语义评定"}</p>
          </div>
          <div class="wt-flex-wrap" role="group" aria-label="{"Filter by source" if is_en else "按来源或瓶颈筛选"}">
            <button type="button" class="wt-flt-btn wt-ldg-flt" data-src="all" aria-pressed="true">{"All (22)" if is_en else "全部 (22)"}</button>
            <button type="button" class="wt-flt-btn wt-ldg-flt" data-src="bottleneck" aria-pressed="false">{"Severe Gaps" if (is_en and bottleneck_mode == "err") else "Watchlist" if is_en else "仅看重度低分" if bottleneck_mode == "err" else "仅看待改进项"} ({bottleneck_cnt})</button>
            <button type="button" class="wt-flt-btn wt-ldg-flt" data-src="auto" aria-pressed="false">{"Auto Formula (2)" if is_en else "纯脚本直出 (2)"}</button>
            <button type="button" class="wt-flt-btn wt-ldg-flt" data-src="hybrid" aria-pressed="false">{"Script + Review (7)" if is_en else "脚本信号+折算 (7)"}</button>
            <button type="button" class="wt-flt-btn wt-ldg-flt" data-src="semantic" aria-pressed="false">{"Semantic Probe (13)" if is_en else "纯语义评定 (13)"}</button>
          </div>
        </div>
        <div class="wt-tbl-wrap">
          <table>
            <thead>
              <tr>
                <th>{"Factor" if is_en else "维度 / 指标"}</th>
                <th>{"Weight & Rule" if is_en else "口径与权重"}</th>
                <th class="wt-num">{"Value" if is_en else "取值"}</th>
                <th>{"Source" if is_en else "来源"}</th>
                <th>{"Basis & Notes" if is_en else "统计说明与给分依据"}</th>
              </tr>
            </thead>
            <tbody id="wt-ledger-body"></tbody>
          </table>
        </div>
      </div>
    </section>

    <section id="panel-probes" class="wt-panel wt-stack-md" hidden>
      {spot_html}
      <section id="probes" class="wt-stack-sm">
        <h2>{"Falsifiable Adversarial Probes" if is_en else "可证伪对抗探针（通用 4 问 + 场景垂类）"}</h2>
        {probe_caps_html}
        <div class="wt-grid-2">{probe_cards}</div>
        {dis_probes_html}
      </section>
      {scan_card_html}
      {visual_html}
    </section>

    <section id="panel-scope" class="wt-panel wt-stack-md" hidden>
      {f'<div class="wt-card">{lenses_html}</div>' if lenses_html else ''}
      {scope_card}
    </section>

    <footer class="wt-foot">
      <span>{"WordTax Diagnostic Report · Print or export to PDF directly" if is_en else "WordTax（表达税）诊断报告 · 可直接打印或导出 PDF 分享"}</span>
      <span>{"Self-contained offline HTML" if is_en else "离线自包含单文件"}</span>
    </footer>
  </div>

  <script>
    const wtLedger = {ledger_json};
    function renderWtLedger(srcFilter) {{
      const rows = srcFilter === 'all'
        ? wtLedger
        : srcFilter === 'bottleneck'
          ? wtLedger.filter(x => x.health === '{bottleneck_mode}')
          : wtLedger.filter(x => x.src === srcFilter);
      const clsMap = {{ auto: 'wt-pill', hybrid: 'wt-pill', semantic: 'wt-pill' }};
      const valMap = {{ ok: 'wt-val-pill wt-val-ok', warn: 'wt-val-pill wt-val-warn', err: 'wt-val-pill wt-val-err' }};
      document.getElementById('wt-ledger-body').innerHTML = rows.map(r => `
        <tr>
          <td class="wt-nowrap"><div class="wt-bold" style="color:var(--wt-ink)">${{r.group}} · ${{r.name}}</div><div class="wt-key-sub">${{r.key}}</div></td>
          <td class="wt-xs wt-muted">${{r.spec}}</td>
          <td class="wt-num"><span class="${{valMap[r.health] || 'wt-val-pill'}}">${{r.val}}</span></td>
          <td class="wt-nowrap"><span class="${{clsMap[r.src] || 'wt-pill'}}">${{r.srcLabel}}</span></td>
          <td class="wt-xs wt-ink2">${{r.noteHtml || r.note}}</td>
        </tr>
      `).join('');
    }}
    renderWtLedger('all');
    document.querySelectorAll('.wt-tab-btn').forEach(btn => {{
      btn.addEventListener('click', () => {{
        document.querySelectorAll('.wt-tab-btn').forEach(b => b.setAttribute('aria-selected', String(b === btn)));
        document.querySelectorAll('.wt-panel').forEach(p => {{ p.hidden = (p.id !== 'panel-' + btn.dataset.tab); }});
      }});
    }});
    document.querySelectorAll('.wt-spot-jump').forEach(link => {{
      link.addEventListener('click', (e) => {{
        e.preventDefault();
        const probesTab = document.querySelector('.wt-tab-btn[data-tab="probes"]');
        if (probesTab) probesTab.click();
        const target = document.getElementById('spot-check-panel');
        if (target) target.scrollIntoView({{ behavior: 'smooth', block: 'start' }});
      }});
    }});
    document.querySelectorAll('.wt-ldg-flt').forEach(btn => {{
      btn.addEventListener('click', () => {{
        document.querySelectorAll('.wt-ldg-flt').forEach(b => b.setAttribute('aria-pressed', String(b === btn)));
        renderWtLedger(btn.dataset.src);
      }});
    }});
    document.querySelectorAll('.wt-rx-flt').forEach(btn => {{
      btn.addEventListener('click', () => {{
        const mode = btn.dataset.rx;
        document.querySelectorAll('.wt-rx-flt').forEach(b => b.setAttribute('aria-pressed', String(b === btn)));
        document.querySelectorAll('.wt-rx-group').forEach(g => {{
          g.hidden = (mode !== 'all' && g.dataset.rxGroup !== mode);
        }});
      }});
    }});
    function toggleRxCard(card, forceCollapsed) {{
      const collapsed = typeof forceCollapsed === 'boolean' ? forceCollapsed : !card.classList.contains('wt-collapsed');
      card.classList.toggle('wt-collapsed', collapsed);
      const hd = card.querySelector('.wt-rx-hd');
      if (hd) hd.setAttribute('aria-expanded', String(!collapsed));
    }}
    document.querySelectorAll('.wt-rx-hd').forEach(hd => {{
      const card = hd.closest('.wt-rx-card');
      hd.addEventListener('click', () => toggleRxCard(card));
      hd.addEventListener('keydown', e => {{
        if (e.key === 'Enter' || e.key === ' ') {{ e.preventDefault(); toggleRxCard(card); }}
      }});
    }});
    const rxToggleBtn = document.getElementById('wt-rx-toggle-all');
    if (rxToggleBtn) {{
      rxToggleBtn.addEventListener('click', () => {{
        const nextCollapsed = rxToggleBtn.dataset.collapsed !== 'true';
        rxToggleBtn.dataset.collapsed = String(nextCollapsed);
        rxToggleBtn.textContent = nextCollapsed
          ? '{"Expand All" if is_en else "展开全部详情"}'
          : '{"Collapse All" if is_en else "折叠为清单视图"}';
        document.querySelectorAll('.wt-rx-card').forEach(c => toggleRxCard(c, nextCollapsed));
      }});
    }}
    document.querySelectorAll('.wt-sum-jump').forEach(link => {{
      link.addEventListener('click', e => {{
        const id = link.dataset.rxJump;
        const card = id ? document.getElementById(id) : null;
        if (!card) return;
        e.preventDefault();
        const actionTab = document.querySelector('.wt-tab-btn[data-tab="action"]');
        if (actionTab) actionTab.click();
        const grp = card.closest('.wt-rx-group');
        if (grp && grp.hidden) {{
          const allFlt = document.querySelector('.wt-rx-flt[data-rx="all"]');
          if (allFlt) allFlt.click();
        }}
        toggleRxCard(card, false);
        card.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
        card.classList.add('wt-rx-flash');
        setTimeout(() => card.classList.remove('wt-rx-flash'), 1500);
      }});
    }});
  </script>
</body>
</html>'''
    return doc
