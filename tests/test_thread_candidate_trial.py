"""Offline retrieval trial contracts, independent of the scored benchmark."""
from pathlib import Path
import runpy

import pytest


RUNNER = Path(__file__).resolve().parents[1] / "evals" / "idea-threads" / "candidates.py"
rank = runpy.run_path(str(RUNNER))["rank"]


def test_channels_are_bounded_and_invariant_to_input_order_and_relabelling():
    quotes = [{"id": str(i), "text": f"Inspect bridge support for section {i}."}
              for i in range(9)]
    query = "bridge support"
    ranked = rank(query, quotes + quotes, k=3)
    assert ranked == rank(query, quotes[::-1], k=3)
    assert set(ranked) == {"baseline", "lexical", "relation", "fusion"}
    assert ranked["relation"] == []
    assert all(len(seq) == len(set(seq)) <= 3 for seq in ranked.values())
    assert len(ranked["lexical"]) == 3
    labels = {str(i): str(8 - i) for i in range(9)}
    renamed = [dict(q, id=labels[q["id"]]) for q in quotes]
    assert rank(query, renamed, k=3) == {
        name: [labels[key] for key in seq] for name, seq in ranked.items()
    }


def test_fusion_recalls_relation_and_direct_match_with_one_budget():
    query = "Can I rebuild the compass from scratch without a template?"
    docs = [
        {"id": "direct", "text": "The compass maintenance guide."},
        {"id": "transfer", "text": "以前跟着教程能织出来，拿走范例却卡住了。"},
        {"id": "echo", "text": query.upper()},
    ]
    output = rank(query, docs, k=2)
    assert output["relation"] == ["transfer"]
    assert output["lexical"] == ["direct"]
    assert set(output["fusion"]) == {"transfer", "direct"}
    assert all("echo" not in order for order in output.values())


def test_lexical_prefers_the_rare_term_and_budget_can_be_zero():
    quotes = [
        {"id": "a", "text": "turbine module"},
        {"id": "b", "text": "turbine control"},
        {"id": "c", "text": "gasket inventory"},
    ]
    assert rank("turbine gasket", quotes, k=1)["lexical"] == ["c"]
    assert not any(rank("turbine gasket", quotes, k=0).values())
    assert not any(rank("   ", quotes).values())
    assert not any(rank("example", []).values())


def test_ambiguous_speaker_is_not_chosen_by_id_at_cutoff():
    same = [{"id": k, "text": "school garden timetable"} for k in ("author", "guest")]
    assert not any(rank("garden timetable", same, k=1).values())
    assert set(rank("garden timetable", same, k=2)["fusion"]) == {"author", "guest"}
    with pytest.raises(ValueError, match="Conflicting"):
        rank("garden timetable", same + [dict(same[0], text="new")])
