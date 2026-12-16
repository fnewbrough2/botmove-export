from botmove.models import MEMORY_TYPES, Fact
from botmove.pipeline import assert_equations, classify, tally


def _selection():
    return {
        "memory": {
            memory_type: {"mode": "keep", "exclude_ids": [], "exclude_tags": [], "date_from": None, "date_to": None}
            for memory_type in MEMORY_TYPES
        }
    }


def test_shared_pool_drops_372_of_424_owner_facts():
    facts = [
        Fact(type="user_profile", text=f"Owner fact number {index} records preference {index}.", source="src-own-memory")
        for index in range(424)
    ]
    shared_ids = {fact.id for fact in facts[:372]}
    result = classify(facts, _selection(), shared_ids)
    dropped = [fact for fact in result.originals if fact.reason == "shared"]
    assert len(dropped) == 372
    assert len(result.packed) == 52
    assert not any(fact.id in shared_ids for fact in result.packed)
    counts = tally(result)["user_profile"]
    assert counts["collected"] == 424
    assert counts["dropped_dup_shared"] == 372
    assert counts["packed"] == 52
    assert_equations(tally(result))


def test_curly_quotes_match_the_same_fact():
    straight = Fact(type="user_profile", text="The owner's archive label is ARCHIVE.", source="pool")
    curly = Fact(type="user_profile", text="The owner\u2019s archive label is ARCHIVE.", source="bot")
    assert straight.id == curly.id
