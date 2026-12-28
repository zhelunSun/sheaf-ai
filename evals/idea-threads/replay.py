"""Offline diagnostic: paired choice, abstention and wider candidate coverage."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from sheaf_ai.threads.discovery import _candidates, _terms, normalize, suggest  # noqa: E402


def main():
    cases = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8-sig"))
    pairs = {
        key: [{"id": key + label, "text": text} for label, text in (("a", a), ("b", b))]
        for key, _, _, a, b, _ in cases
    }
    pool = [record for pair in pairs.values() for record in pair]
    report = Counter()
    for key, group, query, _, _, expected in cases:
        target = key + expected if expected else None
        prediction = suggest(query, pairs[key])
        chosen = prediction["quote"]["id"] if prediction else None
        status = ("correct" if target == chosen else "miss" if chosen is None
                  else "false_link" if target is None else "wrong_choice")
        report[status] += 1
        if group in {"support", "proxy", "premise"}:
            folded = normalize(query)
            candidates = {r["id"] for r, _, _ in _candidates(folded, _terms(folded), pool)}
            report["structure_total"] += 1
            report["structure_correct"] += chosen == target
            report["target_in_pool_candidates"] += target in candidates
        print(key, group, status, chosen)
    print(json.dumps(dict(report), indent=2))


if __name__ == "__main__":
    main()
