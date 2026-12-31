#!/usr/bin/env python3
"""Extract one already-authorized native Lark XML fetch; no network or edits."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

RESOURCES = {"whiteboard", "sheet", "bitable", "img", "source", "html5-block"}
INLINE = {"b", "i", "s", "u", "code", "a", "br", "span", "mention", "cite"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def extract_visual_fingerprint(root):
    """Extract inline semantic color spans, callouts, colored table cells, and empty-line spacers."""
    by_color = {}
    colored_han = 0
    for node in root.iter("span"):
        color = node.get("text-color") or node.get("color")
        if color:
            by_color[color] = by_color.get(color, 0) + 1
            colored_han += len(re.findall(r"[\u4e00-\u9fff]", "".join(node.itertext())))
    callouts = []
    for node in root.iter("callout"):
        callouts.append({
            "emoji": node.get("emoji", ""),
            "background_color": node.get("background-color", ""),
            "border_color": node.get("border-color", ""),
        })
    colored_cells = sum(
        1 for tag in ("td", "th") for node in root.iter(tag) if node.get("background-color")
    )
    # Extract table visual craft fingerprint (v2.4.5): alignment, heatmap tints, multi-group headers
    tbl_nodes = list(root.iter("table"))
    tc_total_cells = 0
    tc_middle_cells = 0
    tc_right_cells = 0
    tc_center_cells = 0
    tc_heatmap_tables = 0
    tc_multigroup_header_tables = 0
    tc_widths = []
    for tbl in tbl_nodes:
        cells = tbl.findall(".//td") + tbl.findall(".//th")
        tc_total_cells += len(cells)
        uniq_bgs = set()
        for c in cells:
            if (c.get("vertical-align") or "").lower() == "middle":
                tc_middle_cells += 1
            bg = (c.get("background-color") or "").strip()
            if bg:
                uniq_bgs.add(bg)
            p_aligns = {(p.get("align") or "").lower() for p in c.findall(".//p") if p.get("align")}
            if "right" in p_aligns:
                tc_right_cells += 1
            if "center" in p_aligns:
                tc_center_cells += 1
        if len(uniq_bgs) >= 4:
            tc_heatmap_tables += 1
        hdr_bgs = {
            (th.get("background-color") or "").strip()
            for th in tbl.findall(".//th")
            if (th.get("background-color") or "").strip()
        }
        if len(hdr_bgs) >= 2:
            tc_multigroup_header_tables += 1
        col_ws = [int(col.get("width")) for col in tbl.findall(".//col") if (col.get("width") or "").isdigit()]
        if col_ws:
            tc_widths.append(sum(col_ws))
    table_craft = {
        "table_count": len(tbl_nodes),
        "total_cells": tc_total_cells,
        "middle_cells": tc_middle_cells,
        "middle_ratio": round(tc_middle_cells / tc_total_cells, 4) if tc_total_cells else 0.0,
        "right_cells": tc_right_cells,
        "center_cells": tc_center_cells,
        "aligned_ratio": round((tc_right_cells + tc_center_cells) / tc_total_cells, 4) if tc_total_cells else 0.0,
        "heatmap_tables": tc_heatmap_tables,
        "multi_group_header_tables": tc_multigroup_header_tables,
        "avg_table_width_px": round(sum(tc_widths) / len(tc_widths), 1) if tc_widths else 0.0,
    }
    # v2.4.6: Extract embedded rich assets (<sheet>/<bitable>/<whiteboard>/<img>) and heading auto-numbering
    embedded_assets = {
        "sheet_count": sum(1 for _ in root.iter("sheet")),
        "bitable_count": sum(1 for _ in root.iter("bitable")),
        "whiteboard_count": sum(1 for _ in root.iter("whiteboard")),
        "img_count": sum(1 for _ in root.iter("img")),
        "source_count": sum(1 for _ in root.iter("source")),
        "html5_count": sum(1 for _ in root.iter("html5-block")),
        "cite_count": sum(1 for _ in root.iter("cite")),
        "auto_numbered_headings": sum(
            1 for tag in ("h1", "h2", "h3", "h4", "h5", "h6")
            for node in root.iter(tag)
            if (node.get("seq") or "").strip().lower() == "auto"
        ),
        "deep_auto_numbered_headings": sum(
            1 for tag in ("h3", "h4", "h5", "h6")
            for node in root.iter(tag)
            if (node.get("seq") or "").strip().lower() == "auto"
        ),
    }
    empty_p_spacers = sum(
        1 for child in list(root) if child.tag == "p" and not "".join(child.itertext()).strip()
    )
    has_ids = any(child.get("id") for child in list(root))
    has_styles = bool(by_color or colored_cells or any(c["background_color"] for c in callouts))
    detail_hint = "full" if (has_styles or has_ids) else "simple_or_unstyled"

    # Compute exact XML-level visual pacing (continuous text vs. visual relief blocks)
    def _tlen(el):
        return len(re.sub(r"\s+", " ", "".join(el.itertext())).strip())

    cur_h = "(开篇)"
    norm_blocks = []
    for child in list(root):
        tag = child.tag.lower()
        if tag in ("title", "h1", "h2", "h3", "h4", "h5", "h6"):
            ht = re.sub(r"\s+", " ", "".join(child.itertext())).strip()
            if ht:
                cur_h = ht[:32]
            norm_blocks.append(("heading", cur_h, 0))
        elif tag in ("whiteboard", "img"):
            norm_blocks.append(("visual", cur_h, 0))
        elif tag == "pre":
            norm_blocks.append(("code", cur_h, 0))
        elif tag == "callout":
            # Single-line plain callouts do not relieve continuous plain-text fatigue (P1-1 Arm 3A/3B)
            c_ps = child.findall(".//p")
            has_bg = bool((child.attrib.get("background-color") or "").strip())
            if has_bg and len(c_ps) >= 2:
                norm_blocks.append(("callout_card", cur_h, 0))
            else:
                cl_c = _tlen(child)
                if cl_c > 0:
                    norm_blocks.append(("text", cur_h, cl_c))
        elif tag == "table":
            if child.find(".//whiteboard") is not None or child.find(".//img") is not None:
                norm_blocks.append(("visual", cur_h, 0))
            else:
                tds = child.findall(".//td") + child.findall(".//th")
                trs = child.findall(".//tr")
                clens = [_tlen(td) for td in tds]
                avg_c = (sum(clens) / len(clens)) if clens else 0.0
                is_compact = (avg_c <= 20.0 and len(trs) <= 13)
                norm_blocks.append(("compact_table" if is_compact else "dense_table", cur_h, sum(clens)))
        elif tag == "p" and (child.find(".//img") is not None or child.find(".//whiteboard") is not None):
            norm_blocks.append(("visual", cur_h, 0))
        else:
            cl = _tlen(child)
            if cl > 0:
                norm_blocks.append(("text", cur_h, cl))

    def _max_span(relief_set):
        best_c, best_h = 0, ""
        cur_c, start_h = 0, ""
        for k, h, c in norm_blocks:
            if k == "heading":
                continue
            if k in relief_set:
                if cur_c > best_c:
                    best_c, best_h = cur_c, start_h
                cur_c, start_h = 0, ""
            else:
                if cur_c == 0:
                    start_h = h
                cur_c += c
        if cur_c > best_c:
            best_c, best_h = cur_c, start_h
        return best_c, best_h

    max_unbroken_c, max_unbroken_h = _max_span({"visual", "compact_table", "code", "callout_card"})
    max_vis_gap_c, max_vis_gap_h = _max_span({"visual"})

    return {
        "detail_hint": detail_hint,
        "text_color_spans": {
            "total": sum(by_color.values()),
            "by_color": dict(sorted(by_color.items(), key=lambda kv: (-kv[1], kv[0]))),
            "colored_han_chars": colored_han,
        },
        "callouts": callouts,
        "colored_cells": colored_cells,
        "table_craft": table_craft,
        "embedded_assets": embedded_assets,
        "empty_p_spacers": empty_p_spacers,
        "pacing": {
            "max_unbroken_text_chars": max_unbroken_c,
            "max_unbroken_text_section": max_unbroken_h,
            "max_visual_gap_chars": max_vis_gap_c,
            "max_visual_gap_section": max_vis_gap_h,
            "visual_count": sum(1 for k, _, _ in norm_blocks if k == "visual"),
            "compact_table_count": sum(1 for k, _, _ in norm_blocks if k == "compact_table"),
            "dense_table_count": sum(1 for k, _, _ in norm_blocks if k == "dense_table"),
        },
    }


def convert(content):
    require("<!DOCTYPE" not in content.upper() and "<!ENTITY" not in content.upper(), "XML declarations are not document text")
    root = ET.fromstring("<root>" + content + "</root>")
    visual_fingerprint = extract_visual_fingerprint(root)
    resources, blocks, warnings = [], [], set()

    def resource(node):
        item = {"type": node.tag, **node.attrib}
        resources.append(item)
        return "<!-- resource " + json.dumps(item, ensure_ascii=False).replace("-->", "--\\u003e") + " -->"

    def inline(node):
        if node.tag in RESOURCES:
            return resource(node)
        value = node.text or ""
        for child in node:
            part = inline(child)
            if child.tag == "b":
                part = "**" + part + "**"
            elif child.tag == "i":
                part = "*" + part + "*"
            elif child.tag == "code":
                part = "`" + part + "`"
            elif child.tag == "a":
                part = "[" + part + "](" + child.get("href", "") + ")"
            elif child.tag == "br":
                part = "<br/>"
            elif child.tag == "cite":
                if not part:
                    cite_title = (child.get("title") or "").strip()
                    cite_doc_id = (child.get("doc-id") or "").strip()
                    if cite_title and cite_doc_id:
                        part = "[@" + cite_title + "](lark://doc/" + cite_doc_id + ")"
                    elif cite_title:
                        part = "@" + cite_title
                    elif cite_doc_id:
                        part = "@doc:" + cite_doc_id
            elif child.tag == "mention" and not part:
                mention_name = (child.get("name") or child.get("title") or "").strip()
                if mention_name:
                    part = "@" + mention_name
            elif child.tag not in INLINE | RESOURCES | {"p", "li", "ol", "ul"}:
                warnings.add("Unknown inline element retained as text: " + child.tag)
            value += part + (child.tail or "")
        return value

    def cell_text(node):
        pieces = []
        if node.text:
            pieces.append(node.text)
        for child in node:
            if child.tag in {"ol", "ul"}:
                pieces.append("<br/>".join(cell_text(li) for li in child))
            elif child.tag == "table":
                warnings.add("Nested table needs native layout review")
                pieces.append(render(child))
            elif child.tag in {"p", "li"}:
                pieces.append(inline(child))
            else:
                wrapper = ET.Element("span")
                wrapper.append(child)
                pieces.append(inline(wrapper))
            if child.tail and child.tag in {"ol", "ul", "p", "li", "table"}:
                pieces.append(child.tail)
        return "<br/>".join(pieces).replace("\n", "<br/>").replace("|", "\\|")

    def table(node):
        rows = []
        for child in node:
            if child.tag == "tr":
                rows.append(child)
            elif child.tag in {"thead", "tbody", "tfoot"}:
                rows.extend(child.findall("tr"))
        grid, occupied = [], {}
        for source_row in rows:
            values, column, next_occupied = {}, 0, {k: v - 1 for k, v in occupied.items() if v > 1}
            for cell in source_row:
                while column in occupied:
                    column += 1
                colspan, rowspan = int(cell.get("colspan", "1")), int(cell.get("rowspan", "1"))
                require(1 <= colspan <= 1000 and 1 <= rowspan <= 1000, "Invalid native cell span")
                require(not any(k in occupied for k in range(column, column + colspan)), "Overlapping native merged cells")
                if colspan > 1 or rowspan > 1:
                    warnings.add("Merged cells preserved in source; Markdown is not the native layout")
                values[column] = cell_text(cell)
                for k in range(column, column + colspan):
                    values.setdefault(k, "")
                    if rowspan > 1:
                        next_occupied[k] = rowspan - 1
                column += colspan
            width = max([*values, *occupied], default=-1) + 1
            grid.append([values.get(k, "") for k in range(width)])
            occupied = next_occupied
        width = max(map(len, grid), default=0)
        lines = ["| " + " | ".join(row + [""] * (width - len(row))) + " |" for row in grid]
        if lines:
            lines.insert(1, "|" + "---|" * width)
        return "\n".join(lines)

    def sequence(node):
        pieces, pending = [], node.text or ""
        for child in node:
            if child.tag in INLINE:
                wrapper = ET.Element("span")
                wrapper.append(child)
                pending += inline(wrapper)
            else:
                if pending.strip():
                    pieces.append(pending)
                pending = ""
                pieces.append(render(child))
                pending += child.tail or ""
        if pending.strip():
            pieces.append(pending)
        return "\n\n".join(pieces)

    def render(node):
        tag = node.tag
        if tag in RESOURCES:
            value = resource(node)
        elif tag == "title" or re.fullmatch(r"h[1-6]", tag):
            value = "#" * (1 if tag == "title" else int(tag[1:])) + " " + inline(node)
        elif tag == "p":
            value = inline(node)
        elif tag == "table":
            value = table(node)
        elif tag in {"ol", "ul"}:
            values = [render(child) for child in node]
            if tag == "ol":
                values = [str(i) + ". " + (v[2:] if v.startswith("- ") else v) for i, v in enumerate(values, int(node.get("start", "1")))]
            value = "\n\n".join(values)
        elif tag == "li":
            value = "- " + sequence(node)
        else:
            warnings.add("Unknown block retained in order: " + tag)
            value = sequence(node)
        if node.get("id"):
            blocks.append({"id": node.get("id"), "type": tag, "rendered": value})
        return value

    text = "\n\n".join(render(node) for node in root) + "\n"
    exclusions = [{"start": match.start(), "end": match.end(), "quote": match[0], "reason": "Native resource locator or table line-break marker, not prose"}
                  for match in re.finditer(r"<!-- resource .*? -->|<br/>", text)]
    for block in blocks:
        raw = block.pop("rendered")
        block.update(starts=[match.start() for match in re.finditer(re.escape(raw), text)] if raw else [], length=len(raw))
    return text, {"basis": "Exclude generated resource and line-break markers only; preserve all author prose and examples", "exclude_spans": exclusions}, {
        "resources": resources, "blocks": blocks, "visual_fingerprint": visual_fingerprint,
        "native_review_notes": sorted(warnings),
        "scope": "All extracted author text, including expanded fold contents; resource content and native layout still require their own authorized reading."
    }


def ingest(args):
    raw = args.input.read_bytes()
    fingerprint = digest(Path(__file__).read_bytes())
    output = args.out_dir.absolute()
    require(not output.is_symlink() and output.resolve() not in args.input.resolve().parents, "Extraction output cannot contain its input or be a symlink")
    if output.exists():
        receipt_path = output / "receipt.json"
        require(receipt_path.is_file() and not receipt_path.is_symlink(), "Existing output is not a verified extraction")
        receipt = json.loads(receipt_path.read_bytes())
        require(receipt.get("input_sha256") == digest(raw) and receipt.get("extractor_sha256") == fingerprint,
                "Input or extractor changed; use a new output directory")
        require(set(receipt.get("outputs", {})) == {"candidate.md", "metrics-input.json", "import.json", "source.json"}, "Invalid extraction receipt")
        for name, expected in receipt["outputs"].items():
            file = output / name
            require(file.is_file() and not file.is_symlink() and digest(file.read_bytes()) == expected, "Cached extraction changed: " + name)
        return {"status": "reused", "directory": str(output), "candidate": str(output / "candidate.md")}
    envelope = json.loads(raw)
    require(envelope.get("ok") is True, "Cannot extract an unsuccessful Lark fetch")
    document = envelope["data"]["document"]
    require(isinstance(document.get("content"), str), "Missing native XML content")
    text, metrics_input, info = convert(document["content"])
    info.update(document_id=document.get("document_id"), revision_id=document.get("revision_id"), input_sha256=digest(raw))
    payloads = {"candidate.md": text.encode(), "metrics-input.json": encoded(metrics_input), "import.json": encoded(info), "source.json": raw}
    output.mkdir(parents=True)
    for name, value in payloads.items():
        (output / name).write_bytes(value)
    (output / "receipt.json").write_bytes(encoded({"input_sha256": digest(raw), "extractor_sha256": fingerprint,
        "outputs": {name: digest(value) for name, value in payloads.items()}}))
    return {"status": "extracted", "directory": str(output), "candidate": str(output / "candidate.md"),
            "metrics_input": str(output / "metrics-input.json"), "document_id": document.get("document_id"),
            "revision_id": document.get("revision_id"), "resource_count": len(info["resources"]), "native_review_notes": info["native_review_notes"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(ingest(args), ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError) as error:
        print(json.dumps({"status": "blocked", "reason": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
