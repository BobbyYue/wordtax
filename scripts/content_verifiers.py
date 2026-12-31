"""Deterministic content verification engines for WordTax P1-2:
1) verify_arithmetic_closure(text):
   Auto-checks 4 high-frequency business arithmetic patterns directly from Markdown/text:
   - Fraction-to-percentage claims: e.g. 74%(68/92), 68/92 (73.9%), 92%, 55/60
   - Delta / growth rate & pp claims: e.g. 1,608 -> 3,538 (+120%), 0.72% -> 0.51% (-0.21pp)
   - Markdown table vertical totals & share-to-100% closure
   - Inline explicit arithmetic equations: e.g. 142.3K x 25% = 35.6K, 68 + 24 = 92
2) verify_action_elements(text, scenario='decision'):
   Extracts concrete action items (tables + action-section bullets) and audits
   Actionability 3-Element Completeness: Owner x Deadline x Acceptance Criteria.
"""
from decimal import Decimal, InvalidOperation
import math
import re


_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
_FENCE_RE = re.compile(r"```.*?```|~~~.*?~~~", re.S)
_MD_LINK_RE = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_BR_RE = re.compile(r"<br\s*/?>", re.I)

_UNIT_SCALE = {
    "": 1.0,
    "k": 1e3,
    "K": 1e3,
    "千": 1e3,
    "万": 1e4,
    "m": 1e6,
    "M": 1e6,
    "百万": 1e6,
    "亿": 1e8,
    "b": 1e9,
    "B": 1e9,
}

_CURRENCY_PREFIX = r"(?:[$¥€£]|US\$|USD\s*|RMB\s*)?"
_NUM_CORE = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_UNIT_PAT = r"(?:万|亿|百万|千|[KMBkmb])?"


def _strip_noise_keep_lines(text: str) -> str:
    """Remove HTML comments and fenced code blocks while preserving line numbers."""
    def _blank_lines(m):
        return "\n" * m.group(0).count("\n")

    s = _FENCE_RE.sub(_blank_lines, text or "")
    s = _COMMENT_RE.sub(_blank_lines, s)
    return s


def _clean_inline(s: str) -> str:
    s = _BR_RE.sub(" ", s)
    s = _MD_LINK_RE.sub(r"\1", s)
    s = re.sub(r"[*_`]", "", s)
    return s.strip()


def _parse_number(num_str: str, unit: str = "") -> float:
    val = float(num_str.replace(",", "").strip())
    scale = _UNIT_SCALE.get((unit or "").strip(), 1.0)
    return val * scale


def _decimal_places(num_str: str) -> int:
    s = num_str.strip().lstrip("+-")
    if "." not in s:
        return 0
    return len(s.split(".", 1)[1])


def _display_tol(num_str: str, min_tol: float = 0.05) -> float:
    dp = _decimal_places(num_str)
    # Half of the last displayed digit + small rounding slack for rounded inputs
    return max(min_tol, 0.5 * (10.0 ** (-dp)) + 0.05)


# ============================================================================
# Engine 1: Deterministic Arithmetic Closure Verifier
# ============================================================================

# Pattern 1A: 74%(68/92), 92%, 55/60, 74%（68 / 92）
_FRAC_PCT_A = re.compile(
    r"(?<![\d.])(\d+(?:\.\d+)?)\s*[%％]\s*(?:[（(]\s*|[,，]\s*)(\d+(?:,\d+)*(?:\.\d+)?)\s*/\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*[）)]?"
)
# Pattern 1B: 68/92（74%）, 68/92 ≈ 73.9%, 68/92 = 73.9%
_FRAC_PCT_B = re.compile(
    r"(?<![\d/\-.])(\d+(?:,\d+)*(?:\.\d+)?)\s*/\s*(\d+(?:,\d+)*(?:\.\d+)?)\s*(?:[（(]\s*(?:约|≈|~)?\s*|[=＝≈~]\s*)(\d+(?:\.\d+)?)\s*[%％]"
)

_UNIT_CHOICE = r"(?:[%％]|万|亿|百万|千|[KMBkmb])"

# Pattern 2: old -> new (delta% / delta pp)
# e.g. 1,608 → 3,538（+120%）, 0.72% → 0.51% (-0.21pp), $270.3K→$196.1K，降 $74.2K / -27.5%
_ARROW_DELTA_RE = re.compile(
    r"(?<![\d/\-.])"
    r"(?:从\s*)?"
    r"(?P<c1>" + _CURRENCY_PREFIX + r")"
    r"(?P<n1>" + _NUM_CORE + r")\s*(?P<u1>" + _UNIT_CHOICE + r"?)"
    r"\s*(?:→|->|⟶|增至|降至|升至|跌至|涨至|变为)\s*"
    r"(?P<c2>" + _CURRENCY_PREFIX + r")"
    r"(?P<n2>" + _NUM_CORE + r")\s*(?P<u2>" + _UNIT_CHOICE + r"?)"
    r"(?P<mid>[^。\n;；|）)]{0,24}?)"
    r"[（(]?\s*(?:同比|环比|增长|上升|上涨|提升|下降|下滑|下跌|减少|降幅|涨幅|变化|净变)?\s*"
    r"(?P<sign>[+\-−]?)\s*(?P<dval>\d+(?:\.\d+)?)\s*(?P<dunit>pp|PP|个百分点|pct|[%％])"
    r"\s*[）)]?"
)

# Pattern 4: Multi-term inline explicit equations: e.g. 72%+25%+3%=100%, $142.3K x 25% = $35.6K
_TERM_PAT = r"(?:" + _CURRENCY_PREFIX + r"(?:" + _NUM_CORE + r")" + r"(?:" + _UNIT_PAT + r")[%％]?)"
_INLINE_EQ_RE = re.compile(
    r"(?<![A-Za-z0-9_./\-+×*÷=＝])"
    r"(?P<lhs>" + _TERM_PAT + r"(?:\s*[+×*÷/\-−]\s*" + _TERM_PAT + r")+)"
    r"\s*[=＝≈]\s*"
    r"(?P<rhs>" + _TERM_PAT + r")"
    r"(?![A-Za-z0-9_./\-])"
)
_SINGLE_TERM_RE = re.compile(
    r"^(?P<c>" + _CURRENCY_PREFIX + r")(?P<num>" + _NUM_CORE + r")(?P<unit>" + _UNIT_PAT + r")(?P<pct>[%％]?)$"
)

_TOTAL_LABEL_RE = re.compile(r"^(?:总计|合计|汇总|小计|全部合计|大盘合计|总和|total|grand\s*total|sum)$", re.I)
_TABLE_SEP_RE = re.compile(r"^\|?[\s:\-|]+\|?$")
_CELL_NUM_RE = re.compile(
    r"^\s*(?P<sign>[+\-−])?\s*" + _CURRENCY_PREFIX + r"(?P<num>" + _NUM_CORE + r")\s*(?P<unit>" + _UNIT_PAT + r")(?P<pct>[%％]?)"
)


def _looks_like_date(num_s: str, den_s: str, line_ctx: str, start_idx: int) -> bool:
    """Guard against mistaking dates like 08/13 or 11/16 for fractions."""
    if "." in num_s or "." in den_s or "," in num_s or "," in den_s:
        return False
    a, b = int(num_s), int(den_s)
    if (len(num_s) == 2 and num_s.startswith("0")) or (len(den_s) == 2 and den_s.startswith("0")):
        return True
    if 1 <= a <= 12 and 1 <= b <= 31:
        around = line_ctx[max(0, start_idx - 8) : min(len(line_ctx), start_idx + 18)]
        if re.search(r"[-–~至]|\d{4}/|月|日|周", around):
            return True
    return False


def _parse_tables(cleaned_text: str):
    """Extract Markdown tables with starting line numbers."""
    tables = []
    lines = cleaned_text.splitlines()
    i = 0
    while i < len(lines):
        if lines[i].lstrip().startswith("|"):
            start_line = i + 1
            raw_rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                s = lines[i].strip()
                if not _TABLE_SEP_RE.fullmatch(s):
                    cells = [_clean_inline(c) for c in s.strip("|").split("|")]
                    raw_rows.append((i + 1, cells))
                i += 1
            if len(raw_rows) >= 3:
                tables.append((start_line, raw_rows))
        else:
            i += 1
    return tables


def _extract_cell_scalar(cell: str):
    """Extract leading numeric scalar & metadata from a table cell, or None if non-numeric/range."""
    s = cell.strip()
    if not s or s in ("-", "—", "–", "N/A", "无"):
        return None
    # Reject ranges / intervals like "1.5～2.5 倍" or "08/13-08/19" or "25%/50%"
    if re.search(r"[～~→]|(?:\d+/\d+)", s):
        return None
    # Allow "1,340（100.0%）" -> extract leading number AND optional parenthetical pct separately
    m = _CELL_NUM_RE.match(s)
    if not m:
        return None
    rest = s[m.end():].strip()
    # Reject if immediately followed by range dash + digit (e.g., "10-20")
    if re.match(r"^[-–]\s*\d", rest):
        return None
    # Reject if cell is long narrative text starting with a number (e.g., "1. 核查预算...")
    if len(s) > 32 and not re.match(r"^[（(]", rest):
        return None
    sign = -1.0 if m.group("sign") in ("-", "−") else 1.0
    unit = m.group("unit") or ""
    is_pct = bool(m.group("pct"))
    val = sign * _parse_number(m.group("num"), "" if is_pct else unit)
    return {
        "val": val,
        "raw_num": m.group("num"),
        "unit": "%" if is_pct else unit,
        "is_pct": is_pct,
        "dp": _decimal_places(m.group("num")),
    }


def verify_arithmetic_closure(text: str) -> dict:
    """Deterministically verify arithmetic closure across fractions, deltas, tables, and inline equations."""
    cleaned = _strip_noise_keep_lines(text)
    lines = cleaned.splitlines()

    matches = []
    mismatches = []
    warnings = []
    seen_keys = set()

    # 1) Fraction-to-percentage checks
    for line_no, raw_line in enumerate(lines, 1):
        line = _clean_inline(raw_line)
        if not line or ("/" not in line):
            continue
        for m in _FRAC_PCT_A.finditer(line):
            pct_s, num_s, den_s = m.group(1), m.group(2), m.group(3)
            if _looks_like_date(num_s, den_s, line, m.start(2)):
                continue
            num, den, stated = _parse_number(num_s), _parse_number(den_s), float(pct_s)
            if den <= 0 or (num > den and stated <= 100):
                continue
            key = ("frac", line_no, m.start(), num_s, den_s, pct_s)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            expected = (num / den) * 100.0
            tol = _display_tol(pct_s, min_tol=0.1)
            diff = abs(stated - expected)
            rec = {
                "kind": "fraction_pct",
                "line": line_no,
                "quote": m.group(0).strip(),
                "expected": f"{expected:.2f}%",
                "actual": f"{pct_s}%",
                "diff": round(diff, 2),
            }
            if diff <= tol:
                matches.append(rec)
            else:
                rec["reason"] = f"分母占比未闭合：{num_s}/{den_s} = {expected:.2f}%，原文写 {pct_s}%（偏差 {diff:.2f}pp，超出展示容差 ±{tol:.2f}pp）"
                mismatches.append(rec)

        for m in _FRAC_PCT_B.finditer(line):
            num_s, den_s, pct_s = m.group(1), m.group(2), m.group(3)
            if _looks_like_date(num_s, den_s, line, m.start(1)):
                continue
            num, den, stated = _parse_number(num_s), _parse_number(den_s), float(pct_s)
            if den <= 0 or (num > den and stated <= 100):
                continue
            key = ("frac", line_no, m.start(), num_s, den_s, pct_s)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            expected = (num / den) * 100.0
            tol = _display_tol(pct_s, min_tol=0.1)
            diff = abs(stated - expected)
            rec = {
                "kind": "fraction_pct",
                "line": line_no,
                "quote": m.group(0).strip(),
                "expected": f"{expected:.2f}%",
                "actual": f"{pct_s}%",
                "diff": round(diff, 2),
            }
            if diff <= tol:
                matches.append(rec)
            else:
                rec["reason"] = f"分母占比未闭合：{num_s}/{den_s} = {expected:.2f}%，原文写 {pct_s}%（偏差 {diff:.2f}pp，超出展示容差 ±{tol:.2f}pp）"
                mismatches.append(rec)

    # 2) Arrow / old->new delta & growth rate checks
    for line_no, raw_line in enumerate(lines, 1):
        line = _clean_inline(raw_line)
        if not line:
            continue
        for m in _ARROW_DELTA_RE.finditer(line):
            n1_s, u1 = m.group("n1"), m.group("u1") or ""
            n2_s, u2 = m.group("n2"), m.group("u2") or ""
            mid_txt = m.group("mid") or ""
            # Guard against crossing into a different subject clause (e.g. "其余地区 -50.5%",
            # or "从 15.3% 降至 12.4%，沉默用户合计从 73.5%")
            if re.search(r"(?:其余|其他|另外|另|同比|其中|占总|占比|合计|总计|分别|而|但)", mid_txt):
                continue
            if re.search(r"(?:从|由|至|到|达|为|占)\s*$", mid_txt):
                continue
            sign_s, dval_s, dunit = m.group("sign") or "", m.group("dval"), m.group("dunit")
            between_n2_and_dval = line[m.end("u2"):m.start("dval")]
            if re.search(r"[，,]", mid_txt):
                after_comma = re.split(r"[，,]", mid_txt)[-1].strip()
                has_delta_cue = bool(
                    sign_s in ("+", "-", "−")
                    or re.search(r"(?:增长|上升|上涨|提升|下降|下滑|下跌|减少|降幅|涨幅|变化|净变|差|降|升|增|减|涨|跌|折合|相当于|即)", between_n2_and_dval)
                )
                if not has_delta_cue:
                    continue
                if after_comma and not re.search(r"(?:增长|上升|上涨|提升|下降|下滑|下跌|减少|降幅|涨幅|变化|净变|差|降|升|增|减|涨|跌|折合|相当于|即|约|合|共|仅|达)", after_comma) and len(after_comma) >= 3:
                    continue
            # Normalize full-width %
            if u1 == "％":
                u1 = "%"
            if u2 == "％":
                u2 = "%"
            # Infer negative sign from Chinese verb context when no explicit +/- sign
            ctx_mid = m.group(0)
            if sign_s in ("-", "−"):
                stated = -float(dval_s)
            elif sign_s == "+":
                stated = float(dval_s)
            else:
                if any(w in ctx_mid for w in ("降至", "跌至", "下降", "下滑", "下跌", "减少", "降幅")):
                    stated = -float(dval_s)
                else:
                    stated = float(dval_s)

            is_pp = dunit.lower() in ("pp", "pct") or dunit == "个百分点"
            # Both operands are percentages?
            both_pct = (u1 == "%" and u2 == "%")
            # Only one has % -> skip ambiguous mismatch
            if (u1 == "%") != (u2 == "%"):
                continue

            # Chinese shared-unit shorthand: e.g. "800 → 740万 (-7.5%)" means "800万 → 740万"
            if not both_pct and not u1 and u2 in ("万", "亿", "千", "百万", "K", "k", "M", "m", "B", "b"):
                u1 = u2

            v1 = _parse_number(n1_s, "" if both_pct else u1)
            v2 = _parse_number(n2_s, "" if both_pct else u2)
            if v1 == 0:
                continue

            key = ("delta", line_no, m.start())
            if key in seen_keys:
                continue
            seen_keys.add(key)

            # Determine expected value & tolerance (account for rounded displayed inputs!)
            if is_pp:
                if not both_pct:
                    continue
                expected = v2 - v1
                # Tolerance from displayed decimals of v1, v2, and delta
                tol = max(_display_tol(dval_s, min_tol=0.05), 0.5 * (10.0 ** (-min(_decimal_places(n1_s), _decimal_places(n2_s)))) * 2.0 + 0.02)
                diff = abs(stated - expected)
                rec = {
                    "kind": "delta_pp",
                    "line": line_no,
                    "quote": m.group(0).strip()[:90],
                    "expected": f"{expected:+.2f}pp",
                    "actual": f"{stated:+.2f}pp",
                    "diff": round(diff, 2),
                }
                if diff <= tol:
                    matches.append(rec)
                else:
                    rec["reason"] = f"百分点差值未闭合：{n1_s}% → {n2_s}% 应为 {expected:+.2f}pp，原文写 {stated:+.2f}pp（偏差 {diff:.2f}pp）"
                    mismatches.append(rec)
            else:
                expected_rel = ((v2 - v1) / abs(v1)) * 100.0
                # Propagate input rounding uncertainty: e.g. 16939 -> 17504 or 1.6K -> 3.5K
                u1_scale = 1.0 if both_pct else _UNIT_SCALE.get(u1, 1.0)
                u2_scale = 1.0 if both_pct else _UNIT_SCALE.get(u2, 1.0)
                err1 = 0.5 * (10.0 ** (-_decimal_places(n1_s))) * u1_scale
                err2 = 0.5 * (10.0 ** (-_decimal_places(n2_s))) * u2_scale
                # Relative error bound from rounding displayed inputs
                rel_input_slack = ((err2 / abs(v1)) + (abs(v2) * err1 / (v1 * v1))) * 100.0
                tol = max(_display_tol(dval_s, min_tol=0.2), min(5.0, rel_input_slack + 0.5 * (10.0 ** (-_decimal_places(dval_s))) + 0.15))
                diff_rel = abs(stated - expected_rel)

                if diff_rel <= tol:
                    matches.append({
                        "kind": "delta_pct",
                        "line": line_no,
                        "quote": m.group(0).strip()[:90],
                        "expected": f"{expected_rel:+.2f}%",
                        "actual": f"{stated:+.2f}%",
                        "diff": round(diff_rel, 2),
                    })
                elif both_pct and abs(stated - (v2 - v1)) <= max(0.15, _display_tol(dval_s, min_tol=0.1)):
                    # Special catch: author wrote "%" when they actually computed percentage points (pp)!
                    warnings.append({
                        "kind": "pct_vs_pp_confusion",
                        "line": line_no,
                        "quote": m.group(0).strip()[:90],
                        "expected": f"{v2 - v1:+.2f}pp（相对变化 {expected_rel:+.1f}%）",
                        "actual": f"{stated:+.2f}%",
                        "reason": f"疑似 % 与 pp 混用：{n1_s}% → {n2_s}% 的差值是 {v2 - v1:+.2f}pp（相对增幅为 {expected_rel:+.1f}%），建议改标 pp 以免误读",
                    })
                else:
                    # Also guard against sign omission when prose says "下降 10%" but value matches -10%
                    if not sign_s and abs(abs(stated) - abs(expected_rel)) <= tol and (v2 < v1) == (expected_rel < 0):
                        matches.append({
                            "kind": "delta_pct",
                            "line": line_no,
                            "quote": m.group(0).strip()[:90],
                            "expected": f"{expected_rel:+.2f}%",
                            "actual": f"{stated:+.2f}%",
                            "diff": round(abs(abs(stated) - abs(expected_rel)), 2),
                        })
                    else:
                        mismatches.append({
                            "kind": "delta_pct",
                            "line": line_no,
                            "quote": m.group(0).strip()[:90],
                            "expected": f"{expected_rel:+.2f}%",
                            "actual": f"{stated:+.2f}%",
                            "diff": round(diff_rel, 2),
                            "reason": f"变化幅度未闭合：{n1_s}{u1} → {n2_s}{u2} 理论变化 {expected_rel:+.2f}%，原文写 {stated:+.2f}%（偏差 {diff_rel:.2f}%，容差 ±{tol:.2f}%）",
                        })

    # 3) Table vertical totals & 100% share columns
    for tbl_start, raw_rows in _parse_tables(cleaned):
        header = raw_rows[0][1]
        data_rows = raw_rows[1:]
        # Find Total row(s)
        for r_idx, (r_line, r_cells) in enumerate(data_rows):
            if not r_cells:
                continue
            first_lbl = r_cells[0].strip()
            if not _TOTAL_LABEL_RE.match(first_lbl):
                continue
            comp_rows = [row for _, row in data_rows[:r_idx] if row and not _TOTAL_LABEL_RE.match(row[0].strip())]
            if len(comp_rows) < 2:
                continue
            ncols = min(len(r_cells), len(header))
            for col in range(1, ncols):
                tot_sc = _extract_cell_scalar(r_cells[col])
                if not tot_sc:
                    continue
                comp_vals = []
                all_valid = True
                for cr in comp_rows:
                    if col >= len(cr):
                        all_valid = False
                        break
                    sc = _extract_cell_scalar(cr[col])
                    if not sc or sc["is_pct"] != tot_sc["is_pct"]:
                        all_valid = False
                        break
                    comp_vals.append(sc)
                if not all_valid or len(comp_vals) < 2:
                    continue
                # Skip rate/average/multiplier/median columns (not additive!)
                col_hdr = header[col] if col < len(header) else ""
                if re.search(r"均值|平均|中位数|倍比|ROAS|CPI|CPM|CTR|CVR|单价|留存|P10|P25|P50|P90|ratio|rate|avg|mean|median|得分|评分", col_hdr, re.I):
                    # Unless total explicitly says 100% (share column!)
                    if not (tot_sc["is_pct"] and abs(tot_sc["val"] - 100.0) <= 0.2):
                        continue
                # For percentage columns, only check additive sum if total is ~100% (or column header indicates share/占比/分布)
                if tot_sc["is_pct"] and abs(tot_sc["val"] - 100.0) > 0.5:
                    if not re.search(r"占比|份额|比例|分布|贡献|share|pct", col_hdr, re.I):
                        continue

                sum_val = sum(c["val"] for c in comp_vals)
                # Rounding slack scales with sqrt(n) or 0.5*n*ulp
                min_dp = min([tot_sc["dp"]] + [c["dp"] for c in comp_vals])
                ulp_scale = 1.0 if tot_sc["is_pct"] else max(_UNIT_SCALE.get(c["unit"], 1.0) for c in comp_vals)
                tol = max(0.5 * (10.0 ** (-min_dp)) * (len(comp_vals) + 1) * ulp_scale, abs(tot_sc["val"]) * 0.005)
                diff = abs(sum_val - tot_sc["val"])
                unit_sfx = "%" if tot_sc["is_pct"] else ""
                rec = {
                    "kind": "table_total",
                    "line": r_line,
                    "quote": f"表「{col_hdr or f'第{col+1}列'}」{len(comp_vals)}行加总 vs {first_lbl}({r_cells[col]})",
                    "expected": f"{sum_val:.2f}{unit_sfx}",
                    "actual": f"{tot_sc['val']:.2f}{unit_sfx}",
                    "diff": round(diff, 2),
                }
                if diff <= tol:
                    matches.append(rec)
                else:
                    rec["reason"] = f"表格纵向加总未闭合：「{col_hdr or f'第{col+1}列'}」明细行之和为 {sum_val:.2f}{unit_sfx}，{first_lbl}行写 {tot_sc['val']:.2f}{unit_sfx}（偏差 {diff:.2f}{unit_sfx}）"
                    mismatches.append(rec)

    # 4) Inline explicit arithmetic equations (supports multi-term chains like 72%+25%+3%=100%)
    for line_no, raw_line in enumerate(lines, 1):
        line = _clean_inline(raw_line)
        if not line or not any(ch in line for ch in ("=", "＝", "≈")):
            continue
        for m in _INLINE_EQ_RE.finditer(line):
            lhs_str, rhs_str = m.group("lhs").strip(), m.group("rhs").strip()
            rm = _SINGLE_TERM_RE.match(rhs_str)
            if not rm:
                continue
            tokens = re.split(r"\s*([+×*÷/\-−])\s*", lhs_str)
            if len(tokens) < 3 or len(tokens) % 2 == 0:
                continue
            # Parse operands & operators cleanly (standard precedence: * / before + -)
            parsed_vals = []
            parsed_pcts = []
            ops = []
            valid_eq = True
            for ti, tok in enumerate(tokens):
                if ti % 2 == 0:
                    tm = _SINGLE_TERM_RE.match(tok.strip())
                    if not tm:
                        valid_eq = False
                        break
                    a_s, u_s, is_p = tm.group("num"), tm.group("unit") or "", bool(tm.group("pct"))
                    # Guard against date like 08-13 = ...
                    if ti == 0 and len(tokens) >= 2 and tokens[1] in ("-", "−") and len(a_s) == 2 and a_s.startswith("0"):
                        valid_eq = False
                        break
                    parsed_vals.append(_parse_number(a_s, "" if is_p else u_s) * (0.01 if is_p else 1.0))
                    parsed_pcts.append(is_p)
                else:
                    ops.append(tok)
            if not valid_eq:
                continue
            # Check unit compatibility for pure +/- chains
            if all(o in ("+", "-", "−") for o in ops) and len(set(parsed_pcts)) > 1:
                continue
            # Evaluate with standard operator precedence
            try:
                # First pass: *, /, ×, ÷
                v_stack = [parsed_vals[0]]
                o_stack = []
                for op, val in zip(ops, parsed_vals[1:]):
                    if op in ("×", "*"):
                        v_stack[-1] *= val
                    elif op in ("÷", "/"):
                        if val == 0:
                            raise ZeroDivisionError()
                        v_stack[-1] /= val
                    else:
                        o_stack.append(op)
                        v_stack.append(val)
                # Second pass: +, -
                expected = v_stack[0]
                for op, val in zip(o_stack, v_stack[1:]):
                    if op == "+":
                        expected += val
                    else:
                        expected -= val
            except ZeroDivisionError:
                continue

            res_s, u3, p3 = rm.group("num"), rm.group("unit") or "", bool(rm.group("pct"))
            res_scale = (0.01 if p3 else _UNIT_SCALE.get(u3, 1.0))
            vres = _parse_number(res_s, "" if p3 else u3) * (0.01 if p3 else 1.0)
            tol = max(0.5 * (10.0 ** (-_decimal_places(res_s))) * res_scale * 1.5, abs(expected) * 0.008)
            diff = abs(vres - expected)
            rec = {
                "kind": "inline_equation",
                "line": line_no,
                "quote": m.group(0).strip(),
                "expected": f"{expected / res_scale:.3g}{u3}{'%' if p3 else ''}",
                "actual": f"{res_s}{u3}{'%' if p3 else ''}",
                "diff": round(diff / res_scale, 3),
            }
            if diff <= tol:
                matches.append(rec)
            else:
                rec["reason"] = f"行内算式未闭合：「{m.group(0).strip()}」理论值约为 {rec['expected']}，原文写 {rec['actual']}"
                mismatches.append(rec)

    checked = len(matches) + len(mismatches)
    closure_rate = round(len(matches) / checked, 4) if checked > 0 else None

    return {
        "feeds_into": "口径严谨 · 数字闭合率",
        "checked_count": checked,
        "matched_count": len(matches),
        "mismatch_count": len(mismatches),
        "warning_count": len(warnings),
        "closure_rate": closure_rate,
        "mismatches": mismatches[:20],
        "warnings": warnings[:15],
        "matches_sample": matches[:8],
    }


# ============================================================================
# Engine 2: Actionability 3-Elements Detector (Owner x Deadline x Acceptance Criteria)
# ============================================================================

_ACTION_SEC_HDR_RE = re.compile(
    r"(?:行动|接下来谁做什么|下一步|优先.*清单|推进计划|落地.*计划|排期|待办|改进建议|优化建议|实施路线|next\s*step|action\s*item|roadmap|todo)",
    re.I,
)
_ARCHIVE_SEC_HDR_RE = re.compile(r"(?:附录|归档|参考资料|appendix|archive|reference)", re.I)

_ACTION_TBL_COL_RE = re.compile(r"(?:建议行动|具体.*动作|行动项|优化动作|跟进措施|落地动作|action\s*item|next\s*step)", re.I)
_EXPERIMENT_TBL_COL_RE = re.compile(r"(?:实验|消融|评测|ablation|experiment|对照组)", re.I)
_OWNER_COL_RE = re.compile(r"(?:负责|主责|协同|责任|执行人|团队|owner|assignee|dri|who)", re.I)
_DEADLINE_COL_RE = re.compile(r"(?:时限|时间|排期|截止|节点|周期|里程碑|deadline|eta|due|when|timeline)", re.I)
_CRITERIA_COL_RE = re.compile(r"(?:验收|完成标准|标准|目标|交付|产出|预期效果|改判|指标|criteria|deliverable|kpi|metric|exit)", re.I)

_OWNER_TEXT_RE = re.compile(
    r"(?:@[A-Za-z0-9_.\-]+|"
    r"(?:客户|模型|研发|产品|运营|数据|分析|算法|工程|商业化|增长|市场|安全|法务|财务|项目|大客|销售|BD|设计|测试|前端|后端|客户端|数仓|平台|技术支持|SRE|QA|PM)"
    r"(?:团队|同学|组|侧|负责人|经理|专家|部门|研发|运营|人员)?|"
    r"(?:主责|负责人|责任人|Owner|DRI|Lead)\s*[：:（(]?\s*[^\s，。；|]{1,12}|"
    r"由\s*[\u4e00-\u9fffA-Za-z0-9/、]{2,14}\s*(?:负责|牵头|跟进|执行|推进|主导)|"
    r"\b(?:team|owner|eng(?:ineering)?|product|ops|analytics|pm|lead|dri)\b)",
    re.I,
)
_DEADLINE_TEXT_RE = re.compile(
    r"(?:T\s*\+\s*\d+(?:\s*个?工作日)?|"
    r"\d+\s*(?:个?工作日|天|周|个月|小时)(?:内|前)|"
    r"(?:本周|下周|本月|下月|月底|年底|季度末)(?:内|前|底|周会前?|评审会前?|[一二三四五六日天]前?)|"
    r"(?:周[一二三四五六日天]|今明两天|次周|首周|阶段[一二三123])(?:内|前|晚间前|中)|"
    r"(?:20\d{2}[-/年])?[01]?\d[月/\-][0-3]?\d[日号]?(?:前|内)|"
    r"\b(?:Q[1-4]|W\d{1,2}|H[12]|M\d{1,2}|Sprint\s*\d+)\b|"
    r"\b(?:by\s+(?:monday|tuesday|wednesday|thursday|friday|eod|eow|q[1-4]|next\s+week)|within\s+\d+\s+(?:days?|weeks?|months?))\b)",
    re.I,
)
_CRITERIA_TEXT_RE = re.compile(
    r"(?:验收|完成标准|达标|止跌|回升|恢复且|不低于|不超过|至少|≥|<=|>=|大于|小于|\d+(?:\.\d+)?\s*%|\$\d|"
    r"(?:上线|发布|交付|合入|落地|完成|输出|产出|建立|建立起|形成|通过|对齐|关闭|修复|回补|核查完毕|定位)"
    r"(?:[^，。；]{0,16}(?:报告|结论|清单|补丁|方案|看板|模板|规则|文档|版本|评审|验证|压测|预算|灰度|指标|阈值|注册表|闭环))|"
    r"(?:ROAS|CTR|CVR|GMV|填充率|消耗|收入|留存|准确率|覆盖率|延迟|耗时)(?:不低于|稳|回升|止跌|提升|恢复|达到|≥|<=|>|<)|"
    r"\b(?:criteria|metric|target|deliverable|ship|launch|verify|pass|slo|kpi)\b)",
    re.I,
)
_PASSIVE_WEAK_RE = re.compile(r"(?:有待进一步|有待确认|暂未明确|需要进一步|待定|TBD|后续再看)", re.I)
_PRIORITY_PREFIX_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])?\s*\*{0,2}\s*P[0-3]\s*[：:|｜]", re.I)


def verify_action_elements(text: str, *, scenario: str = "decision") -> dict:
    """Extract concrete action items and measure Owner x Deadline x Acceptance Criteria completeness."""
    cleaned = _strip_noise_keep_lines(text)
    lines = cleaned.splitlines()

    items = []
    seen_lines = set()

    # Pass 1: Scan Markdown tables that represent action plans
    # Track current heading for each line
    line_heading = {}
    cur_h = ""
    in_archive = False
    line_archive = {}
    for idx, ln in enumerate(lines, 1):
        hm = re.match(r"^(#{1,6})\s+(.*)$", ln.strip())
        if hm:
            cur_h = _clean_inline(hm.group(2))
            if len(hm.group(1)) <= 2:
                in_archive = bool(_ARCHIVE_SEC_HDR_RE.search(cur_h))
        line_heading[idx] = cur_h
        line_archive[idx] = in_archive

    for tbl_start, raw_rows in _parse_tables(cleaned):
        if line_archive.get(tbl_start):
            continue
        headers = raw_rows[0][1]
        if any(_EXPERIMENT_TBL_COL_RE.search(h) for h in headers):
            continue
        has_action_col = any(_ACTION_TBL_COL_RE.search(h) for h in headers)
        in_action_sec = bool(_ACTION_SEC_HDR_RE.search(line_heading.get(tbl_start, "")))
        task_col = any(re.fullmatch(r"工作|任务|事项|task|work item", h.strip(), re.I) for h in headers)
        has_owner_col = any(_OWNER_COL_RE.search(h) for h in headers)
        if not (has_action_col or (has_owner_col and (in_action_sec or task_col))):
            continue

        owner_cols = [i for i, h in enumerate(headers) if _OWNER_COL_RE.search(h)]
        deadline_cols = [i for i, h in enumerate(headers) if _DEADLINE_COL_RE.search(h)]
        criteria_cols = [i for i, h in enumerate(headers) if _CRITERIA_COL_RE.search(h)]
        action_cols = [i for i, h in enumerate(headers) if _ACTION_TBL_COL_RE.search(h)]

        for r_line, cells in raw_rows[1:]:
            if not any(c.strip() for c in cells):
                continue
            row_joined = " | ".join(c for c in cells if c)
            if len(row_joined) < 8:
                continue
            # Evaluate each element using dedicated column first, then full row fallback
            owner_txt = " ".join(cells[i] for i in owner_cols if i < len(cells))
            deadline_txt = " ".join(cells[i] for i in deadline_cols if i < len(cells))
            criteria_txt = " ".join(cells[i] for i in criteria_cols if i < len(cells))

            has_owner = bool(
                (owner_txt.strip() and not _PASSIVE_WEAK_RE.search(owner_txt) and len(owner_txt.strip()) >= 2)
                or _OWNER_TEXT_RE.search(row_joined)
            )
            has_deadline = bool(_DEADLINE_TEXT_RE.search(deadline_txt) or _DEADLINE_TEXT_RE.search(row_joined))
            has_criteria = bool(
                (criteria_txt.strip() and not _PASSIVE_WEAK_RE.search(criteria_txt) and len(criteria_txt.strip()) >= 4)
                or _CRITERIA_TEXT_RE.search(row_joined)
            )
            preview_src = " ".join(cells[i] for i in action_cols if i < len(cells)).strip() or row_joined
            missing = []
            if not has_owner:
                missing.append("责任人")
            if not has_deadline:
                missing.append("时限")
            if not has_criteria:
                missing.append("验收标准")
            score3 = int(has_owner) + int(has_deadline) + int(has_criteria)
            status = "complete" if score3 == 3 else ("partial" if score3 == 2 else "pseudo_action")
            items.append({
                "source": "table",
                "line": r_line,
                "section": line_heading.get(tbl_start, "")[:28],
                "preview": preview_src[:76] + ("…" if len(preview_src) > 76 else ""),
                "has_owner": has_owner,
                "has_deadline": has_deadline,
                "has_criteria": has_criteria,
                "missing": missing,
                "status": status,
            })
            seen_lines.add(r_line)

    # Pass 2: Action bullets / P0-P2 lines inside action sections (when no table already covers that section)
    covered_sections = {it["section"] for it in items if it["source"] == "table"}
    in_action_sec = False
    sec_name = ""
    for line_no, raw_ln in enumerate(lines, 1):
        s = raw_ln.strip()
        if not s:
            continue
        hm = re.match(r"^(#{1,6})\s+(.*)$", s)
        if hm:
            sec_name = _clean_inline(hm.group(2))[:28]
            in_action_sec = bool(_ACTION_SEC_HDR_RE.search(sec_name)) and not line_archive.get(line_no)
            continue
        if s.startswith("|") or line_archive.get(line_no):
            continue
        is_bullet = bool(re.match(r"^(?:[-*+]|\d+[.)])\s+", s))
        is_prio = bool(_PRIORITY_PREFIX_RE.match(s))
        if not ((in_action_sec and sec_name not in covered_sections and is_bullet) or (is_prio and sec_name not in covered_sections)):
            continue
        body = _clean_inline(re.sub(r"^(?:[-*+]|\d+[.)])\s+", "", s))
        if len(body) < 10:
            continue
        has_owner = bool(_OWNER_TEXT_RE.search(body) and not _PASSIVE_WEAK_RE.search(body))
        has_deadline = bool(_DEADLINE_TEXT_RE.search(body))
        has_criteria = bool(_CRITERIA_TEXT_RE.search(body))
        missing = []
        if not has_owner:
            missing.append("责任人")
        if not has_deadline:
            missing.append("时限")
        if not has_criteria:
            missing.append("验收标准")
        score3 = int(has_owner) + int(has_deadline) + int(has_criteria)
        status = "complete" if score3 == 3 else ("partial" if score3 == 2 else "pseudo_action")
        items.append({
            "source": "bullet",
            "line": line_no,
            "section": sec_name,
            "preview": body[:76] + ("…" if len(body) > 76 else ""),
            "has_owner": has_owner,
            "has_deadline": has_deadline,
            "has_criteria": has_criteria,
            "missing": missing,
            "status": status,
        })

    n = len(items)
    applicable = (scenario in ("decision", "execution")) or (n > 0)
    if n > 0:
        owner_n = sum(1 for it in items if it["has_owner"])
        deadline_n = sum(1 for it in items if it["has_deadline"])
        criteria_n = sum(1 for it in items if it["has_criteria"])
        complete_n = sum(1 for it in items if it["status"] == "complete")
        partial_n = sum(1 for it in items if it["status"] == "partial")
        pseudo_n = sum(1 for it in items if it["status"] == "pseudo_action")
        elem_rate = round((owner_n + deadline_n + criteria_n) / (3.0 * n), 4)
        full_rate = round(complete_n / n, 4)
        summary = (
            f"共检出 {n} 条行动项：完整三要素 {complete_n}/{n}（{round(full_rate*100)}%）、"
            f"责任人 {owner_n}/{n}、时限 {deadline_n}/{n}、验收标准 {criteria_n}/{n}"
            + (f"；其中 {pseudo_n} 条为伪行动项（缺 ≥2 要素）" if pseudo_n else "")
        )
    else:
        owner_n = deadline_n = criteria_n = complete_n = partial_n = pseudo_n = 0
        elem_rate = None
        full_rate = None
        summary = (
            "未检出显式行动清单或行动表（若为决策/执行类文档，建议补齐含「责任人 × 时限 × 验收标准」的优先行动表）"
            if scenario in ("decision", "execution")
            else "当前场景无显式行动清单要求（不适用）"
        )

    return {
        "feeds_into": "决策落地 · 可执行性",
        "applicable": applicable,
        "scenario": scenario,
        "action_count": n,
        "complete_count": complete_n,
        "partial_count": partial_n,
        "pseudo_count": pseudo_n,
        "owner_count": owner_n,
        "deadline_count": deadline_n,
        "criteria_count": criteria_n,
        "element_completeness_rate": elem_rate,
        "full_three_element_rate": full_rate,
        "summary": summary,
        "items": items[:15],
    }


def run_all(text: str, *, scenario: str = "decision") -> dict:
    """Run both P1-2 deterministic content verifiers."""
    return {
        "arithmetic_closure": verify_arithmetic_closure(text),
        "action_elements": verify_action_elements(text, scenario=scenario),
    }


def format_verifiers_markdown(verifiers: dict, lang: str = "zh") -> str:
    """Format deterministic arithmetic & action 3-element audit results into concise Markdown."""
    if not verifiers:
        return ""
    ar = verifiers.get("arithmetic_closure") or {}
    ac = verifiers.get("action_elements") or {}
    if lang == "en":
        lines = ["## Deterministic Content Audit (Arithmetic Closure & Action 3-Elements)", ""]
        if ar.get("checked_count", 0) > 0:
            rate = round((ar.get("closure_rate") or 0) * 100, 1)
            lines.append(
                f"- **Arithmetic Closure (Number Accuracy)**: `{ar['matched_count']}/{ar['checked_count']}` matched (`{rate}%`), "
                f"`{ar['mismatch_count']}` mismatch(es), `{ar['warning_count']}` unit warning(s)"
            )
            for m in (ar.get("mismatches") or [])[:5]:
                lines.append(f"  - Line {m['line']}: `{m['quote']}` — expected `{m['expected']}`, found `{m['actual']}`")
            for w in (ar.get("warnings") or [])[:3]:
                lines.append(f"  - Line {w['line']} (warning): `{w['quote']}` — {w['reason']}")
        else:
            lines.append("- **Arithmetic Closure (Number Accuracy)**: No verifiable inline fractions, deltas, equations, or table totals detected.")
        if ac.get("action_count", 0) > 0:
            pct = round((ac.get("element_completeness_rate") or 0) * 100)
            lines.append(
                f"- **Action 3-Elements (Actionability — Owner × Deadline × Criteria)**: `{ac['action_count']}` item(s), "
                f"full 3/3 `{ac['complete_count']}/{ac['action_count']}`, completeness `{pct}%` "
                f"(Owner `{ac['owner_count']}/{ac['action_count']}`, Deadline `{ac['deadline_count']}/{ac['action_count']}`, Criteria `{ac['criteria_count']}/{ac['action_count']}`)"
            )
            for it in (ac.get("items") or [])[:5]:
                if it.get("missing"):
                    lines.append(f"  - Line {it['line']} (missing {', '.join(it['missing'])}): {it['preview']}")
        elif ac.get("applicable"):
            lines.append("- **Action 3-Elements (Actionability)**: No explicit action table or action list detected in a decision/execution document.")
        return "\n".join(lines)

    lines = ["## 确定性内容核验（算术闭合与行动三要素）", ""]
    if ar.get("checked_count", 0) > 0:
        rate = round((ar.get("closure_rate") or 0) * 100, 1)
        lines.append(
            f"- **算术闭合自动验算（口径严谨 · 数字闭合率）**：共复算 `{ar['checked_count']}` 处，闭合 `{ar['matched_count']}` 处（`{rate}%`），"
            f"未闭合 `{ar['mismatch_count']}` 处，口径提示 `{ar['warning_count']}` 处"
        )
        for m in (ar.get("mismatches") or [])[:5]:
            lines.append(f"  - 第 {m['line']} 行：{m['reason']}")
        for w in (ar.get("warnings") or [])[:3]:
            lines.append(f"  - 第 {w['line']} 行（提示）：{w['reason']}")
    else:
        lines.append("- **算术闭合自动验算（口径严谨 · 数字闭合率）**：未检出可自动复算的分母占比、变化幅度、表格合计或行内算式。")

    if ac.get("action_count", 0) > 0:
        lines.append(f"- **行动三要素检测（决策落地 · 可执行性）**：{ac['summary']}")
        for it in (ac.get("items") or [])[:5]:
            if it.get("missing"):
                lines.append(f"  - 第 {it['line']} 行（缺{'、'.join(it['missing'])}）：{it['preview']}")
    elif ac.get("applicable"):
        lines.append(f"- **行动三要素检测（决策落地 · 可执行性）**：{ac['summary']}")
    return "\n".join(lines)
