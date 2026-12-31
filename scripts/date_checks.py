"""Parse calendar validity separately from support and temporal precision."""
from datetime import datetime, timedelta
import re


INSTANT = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})?")


def parse(literal):
    text = literal.strip()
    match = (re.fullmatch(r"(\d{4})年(\d{1,2})月(\d{1,2})日?", text)
             or re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
             or re.fullmatch(r"(\d{4})/(\d{1,2})/(\d{1,2})", text))
    month_only = (re.fullmatch(r"(\d{4})年(\d{1,2})月?", text)
                  or re.fullmatch(r"(\d{4})[-/](\d{1,2})", text))
    year_only = re.fullmatch(r"(\d{4})年?", text)
    if year_only:
        year = int(year_only[1])
        if not 1 <= year <= 9999:
            return {"status": "invalid", "precision": "year"}
        return {"status": "valid", "precision": "year", "lower": datetime(year, 1, 1), "upper": datetime(year, 12, 31, 23, 59, 59, 999999)}
    if match or month_only:
        year, month, day = match.groups() if match else (*month_only.groups(), None)
        year, month = int(year), int(month) if month else None
        try:
            if month is None:
                return parse(str(year))
            if day is not None:
                value = datetime(year, month, int(day))
                upper = datetime.max if value.date() == datetime.max.date() else value + timedelta(days=1) - timedelta(microseconds=1)
                return {"status": "valid", "precision": "day", "lower": value, "upper": upper}
            value = datetime(year, month, 1)
            upper = datetime.max if year == 9999 and month == 12 else (datetime(year + 1, 1, 1) if month == 12 else datetime(year, month + 1, 1)) - timedelta(microseconds=1)
            return {"status": "valid", "precision": "month", "lower": value, "upper": upper}
        except (ValueError, OverflowError):
            return {"status": "invalid", "precision": "day" if day else "month"}
    if INSTANT.fullmatch(text):
        try:
            value = datetime.fromisoformat(text.replace("Z", "+00:00"))
            zone = text[-6:] if re.search(r"[+-]\d{2}:\d{2}$", text) else None
            if zone and (int(zone[1:3]) > 23 or int(zone[4:]) > 59):
                return {"status": "invalid", "precision": "instant"}
            return {"status": "valid", "precision": "instant", "lower": value, "upper": value}
        except ValueError:
            return {"status": "invalid", "precision": "instant"}
    return {"status": "unsupported", "precision": None}


def order(left, right):
    if left["status"] != "valid" or right["status"] != "valid":
        return "unchecked"
    try:
        if left["upper"] <= right["lower"]:
            return "consistent"
        if left["lower"] > right["upper"]:
            return "conflict"
        if left["precision"] == right["precision"] == "instant" and left["lower"] == right["lower"]:
            return "consistent"
        return "unchecked"
    except TypeError:
        return "unchecked"
