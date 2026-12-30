"""Compare retrieval channels with the same mixed pool and five-slot budget."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))
from candidates import rank  # noqa: E402
from sheaf_ai.threads.discovery import _DENIAL, _candidates, _terms, normalize, suggest  # noqa: E402


def explain_silence(query, pool):
    """Audit the frozen display rule separately from the retrieval budget."""
    query = normalize(query)
    if not query or _DENIAL.search(query):
        return "query_excluded"
    terms = _terms(query)
    hits = list(_candidates(query, terms, pool))
    if not hits:
        return "no_candidates"
    scores = [(bool(pattern), len(overlap)) for _, pattern, overlap in hits
              if pattern or (len(overlap) >= 2 and len(overlap) >= 0.6 * len(terms))]
    if not scores:
        return "below_threshold"
    return "tie" if scores.count(max(scores)) > 1 else "unexplained"


def compare(path):
    cases = json.loads(path.read_text(encoding="utf-8-sig"))
    # Opaque IDs and a fixed shuffle keep pair membership and group names out of retrieval.
    pool = []
    for i, (_, _, _, a, b, _) in enumerate(cases):
        for slot, text in enumerate((a, b)):
            pool.append({"id": hashlib.sha256(str(2 * i + slot).encode()).hexdigest(), "text": text})
    mixed = sorted(pool, key=lambda r: r["id"])
    counts = {name: Counter() for name in ("baseline", "lexical", "relation", "fusion")}
    totals = Counter()
    details = []
    for i, (key, group, question, _, _, target) in enumerate(cases):
        ranked = rank(question, mixed, k=5)
        if target not in ("a", "b", None):
            raise ValueError(f"Bad reference for {key}")
        category = "empty" if target is None else "direct" if group == "direct" else "analogy"
        totals[category] += 1
        pair = pool[2 * i:2 * i + 2]
        paired = suggest(question, pair)
        shown = suggest(question, mixed)
        totals["mixed_suggestions"] += shown is not None
        if shown is None:
            totals[explain_silence(question, mixed)] += 1
        if target is None:
            # Other questions' excerpts may be relevant. Only the annotated pair has a null label.
            totals["paired_false_suggestions"] += paired is not None
        else:
            reference, other = pair if target == "a" else reversed(pair)
            desired, distractor = reference["id"], other["id"]
            totals["paired_correct_positive"] += paired is not None and paired["quote"]["id"] == desired
            totals["paired_missed_positive"] += paired is None
            totals["mixed_correct_positive"] += shown is not None and shown["quote"]["id"] == desired
        row = {"key": key, "group": group}
        for name, ids in ranked.items():
            count = counts[name]
            count["slots_used"] += len(ids)
            if target is None:
                count["negative_with_candidates"] += bool(ids)
                continue
            pos = ids.index(desired) + 1 if desired in ids else None
            count[category] += pos is not None
            count[category + "_first"] += pos == 1
            count["distractor_ahead"] += distractor in ids and (pos is None or ids.index(distractor) + 1 < pos)
            row[name] = pos
        details.append(row)
    return {"set": path.name, "pool": len(pool), "k": 5, "totals": totals,
            "channels": counts, "target_rank": details}


if __name__ == "__main__":
    for name in ("cases.json", "transfer.json"):
        report = compare(HERE / name)
        if "--details" not in sys.argv:
            del report["target_rank"]
        print(json.dumps(report, ensure_ascii=False))
