"""Time both owner scopes on disposable libraries, including indexing overhead at read time."""
import argparse
import json
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from sheaf_ai.threads.desk import _DELIVERY, seed, seed_collection  # noqa: E402
from sheaf_ai.threads.lookup import lookup  # noqa: E402
from sheaf_ai.threads.store import ThreadStore  # noqa: E402


def measure(count, runs):
    with TemporaryDirectory(prefix="lookup-") as tmp:
        root = Path(tmp)
        store = ThreadStore(root)
        seed(store)
        seed_collection(root)
        with (root / "index.jsonl").open("a", encoding="utf-8") as index:
            for i in range(1, count):
                key = f"2026-11_{i}"
                record = json.dumps({"id": key, "title": f"Log {i}"})
                index.write(record + "\n")
                (root / "entries" / "2026-11" / f"{key}.json").write_text(record, encoding="utf-8")
                (root / "raw" / f"{key}.txt").write_text(
                    f"Sample {i}\n" + ("一份报告记录每株树的直径和高度。" * 12 + "\n") * 4,
                    encoding="utf-8",
                )
        timings = {"personal": [], "all": []}
        for _ in range(runs):
            for scope, samples in timings.items():
                start = perf_counter()
                result = lookup(store, _DELIVERY, scope)
                samples.append(round((perf_counter() - start) * 1000, 2))
                assert not result["partial"] and not result["matches"]
                assert bool(result["suggestion"]) == (scope == "all")
        return {"articles": count, "notes": 3, "runs_ms": timings,
                "median_ms": {name: median(values) for name, values in timings.items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--articles", type=int, default=100)
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()
    if min(args.articles, args.runs) < 1:
        parser.error("Use positive counts")
    print(json.dumps(measure(args.articles, args.runs)))
