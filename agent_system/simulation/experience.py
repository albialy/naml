"""Bounded account/project-scoped program templates. Never cache answers or source text."""
import copy
import hashlib
import json

from . import math_program as math


def signature(sources):
    # Exact wording, boundaries, signs and percentage markers must survive substitution.
    shape, slots = [], {}
    for source_id, text in enumerate(sources):
        text = text.translate(math.TRANS)
        chunks, cursor = [], 0
        for pos, match in enumerate(math.TOKEN.finditer(text)):
            chunks.append(text[cursor:match.start(1)])
            cursor = match.end(1)
            slots[source_id, pos] = match.group(1)
        shape.append(chunks + [text[cursor:]])
    return hashlib.sha256(json.dumps(shape).encode()).hexdigest(), slots


def remember(db, key, sources, answer, check):
    if check["state"] != "scope_checked" or check["unmatched"]:
        return False
    digest, slots = signature(sources)
    reverse = {(i, n): pos for (i, pos), n in slots.items()}
    if len(reverse) != len(slots):
        return False
    plan = math.parse(answer)
    if len(plan["inputs"]) != len(slots):
        return False
    for row in plan["inputs"]:
        row[1] = reverse[row[0], row[1].translate(math.TRANS)]
    entry = {"signature": digest, "template": plan}
    db.mutate_document(key, lambda rows: [entry]+[r for r in rows if r["signature"]!=digest][:19], [])
    return True


def replay(db, key, sources):
    digest, slots = signature(sources)
    for row in db.get_document(key, []):
        if row["signature"] != digest:
            continue
        plan = copy.deepcopy(row["template"])
        for item in plan["inputs"]:
            item[1] = slots[item[0], item[1]]
        result = math.execute(json.dumps(plan), sources[0], sources[1:])
        check = result["verification"]
        if check["state"] == "scope_checked" and not check["unmatched"]:
            return result
    return None


def operations(raw):
    """Store only bounded operation codes and integer references, even on rejection."""
    try:
        plan = math.parse(raw)
        return [[s[0], *s[1:]] for s in plan["steps"][:32]
                if isinstance(s, list) and 2 <= len(s) <= 3 and s[0] in math.OPS
                and all(type(r) is int and 0 < r <= 52 for r in s[1:])]
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return []
