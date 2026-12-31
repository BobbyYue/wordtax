"""Lossless, bounded transport for explicitly selected review units."""
import re


UNIT = re.compile(r"([A-Z])(\d{5})\Z")
RANGE = re.compile(r"([A-Z])(\d{5})\.\.([A-Z])(\d{5})\Z")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def compact(ids):
    require(isinstance(ids, list) and all(isinstance(i, str) for i in ids), "Unit IDs must be a list of strings")
    require(len(ids) == len(set(ids)), "Duplicate unit ID")
    result, index = [], 0
    while index < len(ids):
        first = UNIT.fullmatch(ids[index])
        end = index + 1
        if first:
            while end < len(ids):
                last = UNIT.fullmatch(ids[end])
                if not last or last[1] != first[1] or int(last[2]) != int(first[2]) + end - index:
                    break
                end += 1
        if end - index >= 3:
            result.append(ids[index] + ".." + ids[end - 1])
        else:
            result.extend(ids[index:end])
        index = end
    return result


def expand(refs, allowed):
    require(isinstance(refs, list), "Unit references must be an explicit list")
    allowed = set(allowed)
    result, seen = [], set()
    for ref in refs:
        require(isinstance(ref, str), "Unit references must be strings")
        match = RANGE.fullmatch(ref)
        if match:
            prefix, begin, other, end = match.groups()
            begin, end = int(begin), int(end)
            require(prefix == other and begin <= end and end - begin + 1 <= len(allowed), "Invalid or oversized unit range")
            chosen = [f"{prefix}{number:05d}" for number in range(begin, end + 1)]
        else:
            require(".." not in ref, "Malformed unit range")
            chosen = [ref]
        require(set(chosen) <= allowed, "Unknown or ineligible unit reference")
        require(not seen.intersection(chosen), "Duplicate or overlapping unit references")
        seen.update(chosen)
        result.extend(chosen)
    return result
