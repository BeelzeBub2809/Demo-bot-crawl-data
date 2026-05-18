from __future__ import annotations

import re

from utils.japanese import normalize_name_for_email, split_japanese_name


ALL_PATTERNS = (
    "first.last",
    "flast",
    "firstlast",
    "first",
    "last.first",
    "f.last",
    "first_last",
    "lastfirst",
    "last.f",
    "lastfirstinitial",
    "first-last",
    "firstl",
    "lfirst",
    "l.first",
)


def get_common_patterns(first_name: str, last_name: str) -> list[dict]:
    first = normalize_name_for_email(first_name)
    last = normalize_name_for_email(last_name)
    if not first and not last:
        return []
    f = first[:1]
    l = last[:1]
    values = {
        "first.last": f"{first}.{last}" if first and last else "",
        "flast": f"{f}{last}" if f and last else "",
        "firstlast": f"{first}{last}" if first and last else "",
        "first": first if first else "",
        "last.first": f"{last}.{first}" if first and last else "",
        "f.last": f"{f}.{last}" if f and last else "",
        "first_last": f"{first}_{last}" if first and last else "",
        "lastfirst": f"{last}{first}" if first and last else "",
        "last.f": f"{last}.{f}" if last and f else "",
        "lastfirstinitial": f"{last}{f}" if last and f else "",
        "first-last": f"{first}-{last}" if first and last else "",
        "firstl": f"{first}{l}" if first and l else "",
        "lfirst": f"{l}{first}" if l and first else "",
        "l.first": f"{l}.{first}" if l and first else "",
    }
    return [{"pattern": key, "local_part": value} for key, value in values.items() if value]


def generate_variants(full_name: str, domain: str, known_pattern: str | None = None) -> list[dict]:
    last_name, first_name = split_japanese_name(full_name)
    patterns = get_common_patterns(first_name, last_name)
    if known_pattern:
        patterns = [item for item in patterns if item["pattern"] == known_pattern]
        if not patterns:
            patterns = get_common_patterns(first_name, last_name)
    return [{"email": f"{item['local_part']}@{domain}", "pattern": item["pattern"]} for item in patterns]


def generate_priority_variants(full_name: str, domain: str, company_pattern: str | None = None) -> list[dict]:
    all_variants = generate_variants(full_name, domain)
    if not company_pattern:
        return all_variants
    prioritized = [v for v in all_variants if v["pattern"] == company_pattern]
    rest = [v for v in all_variants if v["pattern"] != company_pattern]
    return prioritized + rest


def detect_pattern_from_known_email(known_email: str, full_name: str, domain: str) -> str | None:
    known = known_email.lower().strip()
    local_part = known.split("@")[0]
    last_name, first_name = split_japanese_name(full_name)
    if not first_name and not last_name:
        local_lower = local_part.lower()
        for prefix in ("info", "contact", "sales", "support", "recruit"):
            if local_lower == prefix:
                return prefix
        return None
    first = normalize_name_for_email(first_name)
    last = normalize_name_for_email(last_name)
    f = first[:1]
    l = last[:1]
    candidates = {
        f"{first}.{last}": "first.last",
        f"{f}{last}": "flast",
        f"{first}{last}": "firstlast",
        f"{first}": "first",
        f"{last}.{first}": "last.first",
        f"{f}.{last}": "f.last",
        f"{first}_{last}": "first_last",
        f"{last}{first}": "lastfirst",
        f"{last}.{f}": "last.f",
        f"{last}{f}": "lastfirstinitial",
        f"{first}-{last}": "first-last",
        f"{first}{l}": "firstl",
        f"{l}{first}": "lfirst",
        f"{l}.{first}": "l.first",
    }
    return candidates.get(local_part)


def detect_company_pattern_from_emails(found_emails: list[str], bod_names: list[str], domain: str) -> dict:
    votes: dict[str, int] = {}
    for email in found_emails:
        local = email.lower().split("@")[0]
        if local in {"info", "contact", "sales", "support", "recruit"}:
            continue
        for name in bod_names:
            pattern = detect_pattern_from_known_email(email, name, domain)
            if pattern:
                votes[pattern] = votes.get(pattern, 0) + 1

    if not votes:
        return {"pattern": None, "votes": {}, "confidence": 0.0}

    ranked = sorted(votes.items(), key=lambda item: (-item[1], item[0]))
    top_pattern, top_votes = ranked[0]
    total_votes = sum(votes.values())
    runner_up_votes = ranked[1][1] if len(ranked) > 1 else 0
    confidence = 100.0 * top_votes / max(1, total_votes)
    if top_votes == runner_up_votes:
        confidence = min(confidence, 55.0)
    return {"pattern": top_pattern, "votes": votes, "confidence": round(confidence, 2)}
