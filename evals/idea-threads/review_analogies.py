"""Replay synthetic analogy suggestions separately from exact-quotation lookup."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))
from candidates import rank  # noqa: E402
from experimental_rules import BUDGET, review, shortlist  # noqa: E402
from sheaf_ai.threads.discovery import _terms, normalize, suggest  # noqa: E402
from sheaf_ai.threads.lookup import lookup  # noqa: E402
from sheaf_ai.threads.store import ThreadStore  # noqa: E402


def _choice(result):
    return result["quote"]["text"] if result else None


def _score(counts, group, selected, expected):
    if expected is None:
        counts["negative_shown" if selected else "negative_empty"] += 1
    elif group == "direct":
        counts["direct_suggestion" if selected else "direct_empty"] += 1
    elif selected is None:
        counts["missed"] += 1
    else:
        counts["hit" if selected == expected else "other"] += 1


def _fixed_budget(counts, name, query, candidates, expected, group, labels):
    first = candidates[0]["text"] if candidates else None
    checked = _choice(review(query, candidates))
    _score(counts[name + "_first"], group, first, expected)
    _score(counts[name + "_review"], group, checked, expected)
    target_in_pool = expected is not None and expected in {c["text"] for c in candidates}
    if expected is not None and group != "direct":
        counts[name + "_coverage"]["included" if target_in_pool else "omitted"] += 1
    return {"options": [labels[c["text"]] for c in candidates],
            "first": labels.get(first), "review": labels.get(checked)}


def compare(path, *, details=False):
    cases = json.loads(path.read_text(encoding="utf-8-sig"))
    # No question ID, pair membership or labels in retrieval input. Keep
    # distinct fixture texts so results can be mapped back to their references.
    labels = {}
    pool = []
    for key, _, _, a, b, target in cases:
        if target not in ("a", "b", None):
            raise ValueError(f"Invalid answer in {key}")
        for side, text in (("a", a), ("b", b)):
            if text in labels:
                raise ValueError("Use distinct synthetic passages for this diagnostic")
            labels[text] = key + side
            pool.append({"id": hashlib.sha256(str(len(pool)).encode()).hexdigest(), "text": text})
    if len(set(labels.values())) != len(labels):
        raise ValueError("Use distinct question IDs")
    by_id = {q["id"]: q for q in pool}
    mixed = sorted(pool, key=lambda q: q["id"])
    names = ("legacy_display", "alpha_display", "legacy_paired", "experimental_paired",
             "baseline_coverage", "baseline_first", "baseline_review",
             "experimental_coverage", "experimental_first", "experimental_review", "verbatim", "zero_shared")
    counts = {name: Counter() for name in names}
    rows = []
    with TemporaryDirectory(prefix="sheaf-analogy-") as folder:
        store = ThreadStore(Path(folder))
        for quote in mixed:
            store.save(quote["text"], "synthetic", quote["id"], "unknown", "quote")
        for index, (key, group, question, a, b, target) in enumerate(cases):
            expected = {"a": a, "b": b, None: None}[target]
            baseline = rank(question, mixed, k=BUDGET)["baseline"]
            record = {"key": key, "group": group, "reference": labels.get(expected)}
            for name, choices in (("baseline", [by_id[x] for x in baseline]),
                                  ("experimental", shortlist(question, iter(mixed)))):
                record[name] = _fixed_budget(
                    counts, name, question, choices, expected, group, labels
                )
            result = lookup(store, question, "personal")
            shown = _choice(result["suggestion"])
            matches = [match["text"] for match in result["matches"]]
            record["verbatim"] = [labels[m] for m in matches]
            if group == "direct":
                counts["verbatim"]["found" if expected in matches else "missing"] += 1
            elif matches:
                counts["verbatim"]["other_queries_with_match"] += 1
            pair = pool[2 * index:2 * index + 2]
            paired = _choice(review(question, shortlist(question, iter(pair))))
            for name, selected in (("legacy_display", _choice(suggest(question, mixed))),
                                   ("alpha_display", shown),
                                   ("legacy_paired", _choice(suggest(question, pair))),
                                   ("experimental_paired", paired)):
                _score(counts[name], group, selected, expected)
                record[name] = labels.get(selected)
            if (expected is not None and group != "direct"
                    and not _terms(normalize(question)) & _terms(normalize(expected))):
                _score(counts["zero_shared"], group, shown, expected)
            rows.append(record)
    result = {"fixture": path.name, "cases": len(cases), "passages": len(pool),
              "budget": BUDGET, **counts}
    if details:
        result["results"] = rows
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path, nargs="*", default=[
        HERE / name for name in ("cases.json", "transfer.json", "natural.json", "compact.json", "independent.json")
    ])
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    for fixture in args.fixture:
        print(json.dumps(compare(fixture, details=args.details), ensure_ascii=False))
