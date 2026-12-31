"""Separate in-document calculations and language from external verification."""
from decimal import Decimal, InvalidOperation, localcontext
import ast
import csv
from itertools import chain
import re


CLAIM_KINDS = {"external_fact", "author_proposal", "example", "fiction"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def claim_kind(item):
    kind = item.get("kind", "external_fact")
    require(kind in CLAIM_KINDS, "Unknown claim kind")
    if kind != "external_fact":
        require(isinstance(item.get("classification_reason"), str) and item["classification_reason"].strip(),
                "Explain why this statement is a proposal, example or authorized fiction")
    return kind


def decimal(value):
    require(isinstance(value, str) and value.strip(), "Numeric operands must be exact decimal strings")
    require(re.fullmatch(r"[+-]?(?:[0-9]{1,32}(?:\.[0-9]{1,12})?|\.[0-9]{1,12})", value.strip()),
            "Use plain decimal literals, up to 32 integer and 12 fractional digits")
    try:
        number = Decimal(value)
    except InvalidOperation as error:
        raise ValueError("Invalid decimal input") from error
    require(number.is_finite(), "Non-finite numeric operand")
    return number


def display_tolerance(number):
    return Decimal("0.5").scaleb(number.as_tuple().exponent)


def field_in_quote(literal, quote):
    normalized = "".join(c for c in literal if not c.isspace())
    if not normalized:
        return False
    # Native sheet snapshots explicitly mark CSV records; commas there separate fields.
    sheet_row = re.compile(r"\[row=\d+\][ \t]+")
    if sheet_row.match(quote.lstrip()):
        stream = iter(quote.splitlines(keepends=True))
        match_found = False
        try:
            for line in stream:
                if not line.strip():
                    continue
                match = sheet_row.match(line)
                if not match:
                    return False
                # The reader consumes continuation lines only while a quoted field is open.
                record = next(csv.reader(chain((line[match.end():],), stream), strict=True))
                match_found |= any("".join(c for c in field if not c.isspace()) == normalized for field in record)
        except csv.Error:
            return False
        return match_found
    pattern = r"\s*".join(map(re.escape, normalized))
    if any(c.isdecimal() for c in normalized):
        pattern = r"(?<![\d+−-])(?<!\d[.,])" + pattern + r"(?!\d|[.,]\d|[ \t]*[%％])"
    return bool(re.search(pattern, quote))


def derived(check, sources):
    """Recompute a displayed result from exact source spans, without eval."""
    require(isinstance(check, dict) and set(check) == {"expression", "result", "precision", "population", "unit", "basis"}, "Derived evidence needs expression, displayed result, precision, population, unit and basis")
    require(all(isinstance(check[k], str) and check[k].strip() for k in ("population", "unit", "basis")), "Identify the derived value's denominator, unit and inference")
    precision = check["precision"]
    require(type(precision) is int and 0 <= precision <= 12, "Declare actual displayed decimal precision")
    count = [0]
    def visit(node, depth=0):
        require(isinstance(node, dict) and depth <= 12, "Bound the arithmetic derivation")
        count[0] += 1
        require(count[0] <= 256, "Derived evidence exceeds the bounded arithmetic contract")
        if "source_index" in node:
            require(set(node) == {"source_index", "start", "end", "quote"}, "Source operands must be exact numeric spans")
            i, a, b = node["source_index"], node["start"], node["end"]
            require(type(i) is int and 0 <= i < len(sources) and isinstance(sources[i], str), "Derived operand lacks a readable bound source")
            require(type(a) is int and type(b) is int and 0 <= a < b <= len(sources[i]) and node["quote"] == sources[i][a:b], "Derived operand differs from its source")
            literal = node["quote"].strip()
            require(re.fullmatch(r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?%?", literal), "Operand must be a numeric literal, not an extracted assertion")
            return decimal(literal.rstrip("%").replace(",", "")) / (100 if literal.endswith("%") else 1)
        require(set(node) == {"operation", "operands"} and node["operation"] in {"sum", "difference", "product", "ratio", "percentage"}, "Only bounded decimal operations are supported")
        children = node["operands"]
        require(isinstance(children, list) and len(children) >= 2 and
                (node["operation"] in {"sum", "product"} or len(children) == 2), "Wrong derivation operand count")
        values = [visit(child, depth + 1) for child in children]
        if node["operation"] == "sum": return sum(values)
        if node["operation"] == "difference": return values[0] - values[1]
        if node["operation"] == "product":
            value = Decimal(1)
            for factor in values: value *= factor
            return value
        require(values[1] != 0, "Derived evidence has a zero denominator")
        return values[0] / values[1] * (100 if node["operation"] == "percentage" else 1)
    with localcontext() as context:
        context.prec = 50
        expected = visit(check["expression"])
        actual = decimal(check["result"])
        require(-actual.as_tuple().exponent == precision, "Declared precision must equal the displayed result's fractional digits")
        tolerance = display_tolerance(actual)
        return {"status": "match" if abs(actual - expected) <= tolerance else "mismatch", "expected": str(expected),
                "actual": str(actual), "tolerance": str(tolerance), "nodes": count[0], "basis": check["basis"]}


def calculate(check, text):
    require(isinstance(check, dict) and set(check) <= {"operation", "operands", "result", "tolerance", "basis"}, "Unknown numeric calculation field")
    operation = check.get("operation")
    require(operation in {"sum", "difference", "product", "ratio", "percentage"}, "Use a supported numeric operation, never executable expressions")
    require(isinstance(check.get("basis"), str) and check["basis"].strip(), "Explain the equation, units and common comparison scope")
    values = []
    for operand in check.get("operands", []):
        a, b = operand.get("start"), operand.get("end")
        require(type(a) is int and type(b) is int and 0 <= a < b <= len(text) and operand.get("quote") == text[a:b], "Operand must match the actual text")
        values.append(decimal(operand["quote"]))
    require(len(values) >= 2 and (operation in {"sum", "product"} or len(values) == 2), "Wrong number of numeric operands")
    with localcontext() as context:
        context.prec = 50
        if operation == "sum":
            expected = sum(values)
        elif operation == "difference":
            expected = values[0] - values[1]
        elif operation == "product":
            expected = Decimal(1)
            for value in values:
                expected *= value
        else:
            if values[1] == 0:
                return {"status": "undefined", "reason": "分母为0，不能产生有效比率"}
            expected = values[0] / values[1] * (100 if operation == "percentage" else 1)
        actual = decimal(check.get("result"))
        # Half a display unit is the default and the maximum, not an arbitrary error budget.
        tolerance = decimal(check["tolerance"]) if "tolerance" in check else display_tolerance(actual)
        require(0 <= tolerance <= display_tolerance(actual), "Tolerance must be at most half the last displayed decimal unit")
        return {"status": "match" if abs(actual - expected) <= tolerance else "mismatch",
                "expected": str(expected), "actual": str(actual), "tolerance": str(tolerance)}


def literal_value(source):
    source = source.translate(str.maketrans({"×": "*", "÷": "/", "−": "-"}))
    tree = ast.parse(source, mode="eval")
    require(sum(1 for _ in ast.walk(tree)) <= 128, "Literal equation exceeds the bounded arithmetic reader")
    def visit(node):
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in {int, float}:
            return decimal(ast.get_source_segment(source, node))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            value = visit(node.operand)
            return -value if isinstance(node.op, ast.USub) else value
        require(isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)), "Only decimal arithmetic is allowed")
        left, right = visit(node.left), visit(node.right)
        if isinstance(node.op, ast.Add): return left + right
        if isinstance(node.op, ast.Sub): return left - right
        if isinstance(node.op, ast.Mult): return left * right
        if right == 0: raise ZeroDivisionError("zero denominator")
        return left / right
    with localcontext() as context:
        context.prec = 50
        return visit(tree)


def numeric_rows(text, fields, sources, masked=None):
    inventory_missing = fields is None
    fields = fields or []
    checked, matched, undefined, pending = 0, 0, 0, 0
    records = []
    for field in fields:
        kind = field.get("kind", "source")
        require(kind in {"source", "calculation", "example", "internal"}, "Unknown numeric-field kind")
        if "calculation" not in field:
            if kind == "calculation":
                pending += 1
                records.append({"id": field["id"], "status": "pending", "reason": "缺少式子或原文操作数"})
            continue
        outcome = calculate(field["calculation"], text)
        actual = text[field["span"]["start"]:field["span"]["end"]]
        require(actual.strip().rstrip("%％") == field["calculation"]["result"].strip(), "Calculation result differs from the registered original value")
        checked += 1
        matched += outcome["status"] == "match"
        undefined += outcome["status"] == "undefined"
        records.append({"id": field["id"], "span": field["span"], **outcome})
    expression = r"-?\d+(?:\.\d+)?(?:\s*[+−\-×*÷/]\s*-?\d+(?:\.\d+)?)*"
    pattern = r"(?<![A-Za-z0-9_.])(" + expression + r")\s*[=＝]\s*(" + expression + r")(?![A-Za-z0-9_.])"
    visible = masked if masked is not None else text
    for match in re.finditer(pattern, visible):
        before, after = visible[:match.start()].rstrip(), visible[match.end():].lstrip()
        if before and before[-1] in "+−-×*÷/=＝" or after and after[0] in "+−-×*÷/=＝":
            continue
        if not re.search(r"[+−\-×*÷/]", match[1] + match[2]):
            continue
        a, b = match.span(2)
        if any(r.get("span", {}).get("start") == a and r.get("span", {}).get("end") == b for r in records):
            continue
        try:
            left, right = literal_value(match[1]), literal_value(match[2])
            outcome = {"status": "match" if left == right else "mismatch", "expected": str(left), "actual": str(right), "tolerance": "0"}
        except ZeroDivisionError:
            outcome = {"status": "undefined", "reason": "字面算式存在零分母"}
        except (ValueError, SyntaxError):
            pending += 1
            records.append({"id": "literal@" + str(a), "span": {"start": a, "end": b, "quote": text[a:b]}, "status": "pending", "reason": "超出安全算术读取范围，需登记核对"})
            continue
        checked += 1
        matched += outcome["status"] == "match"
        undefined += outcome["status"] == "undefined"
        records.append({"id": "literal@" + str(a), "span": {"start": a, "end": b, "quote": text[a:b]}, **outcome})
    eligible = checked + pending
    return {"id": "numeric_consistency", "state": "partial" if pending or inventory_missing and eligible else "unmeasured" if inventory_missing else "measured" if eligible else "not_applicable",
            "values": {"eligible": eligible, "checked": checked, "matched": matched, "mismatched": checked - matched - undefined,
                       "undefined": undefined, "pending": pending, "inventory_missing": inventory_missing, "complete": not pending and not inventory_missing, "records": records} if eligible or not inventory_missing else None,
            "scope": "复算已登记算式和可见的简单字面算式；数字清单缺失仍单列。没有外部来源仍可检查算术，不推断未写明的单位或业务关系"}


def event_facts(events, sources):
    if events is None:
        return {"id": "event_facts", "state": "unmeasured", "values": None, "scope": "尚未完成事件清单，历史事实核验范围待定"}
    checked, pending, records = 0, 0, []
    for event in events:
        if claim_kind(event) != "external_fact":
            continue
        index, quote = event.get("source_index"), event.get("source_quote")
        supported = type(index) is int and 0 <= index < len(sources) and isinstance(sources[index], str) and isinstance(quote, str) and bool(quote) and quote in sources[index]
        checked += supported
        pending += not supported
        records.append({"id": event["id"], "status": "source_bound" if supported else "pending"})
    n = checked + pending
    return {"id": "event_facts", "state": "partial" if pending else "measured" if n else "not_applicable",
            "values": {"eligible": n, "checked": checked, "pending": pending, "complete": not pending, "records": records},
            "scope": "逐项登记历史事件是否有可读证据；引文字面匹配之外的真实性由专业事实检查判断，不改变时态或体貌的一致性结论"}
