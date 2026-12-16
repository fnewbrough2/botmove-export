from botmove.split import looks_truncated, rejoin, split_text


def test_short_fact_is_unchanged():
    text = "The owner prefers a short weekly summary on Monday morning."
    assert split_text(text) == [text]


def test_boundary_at_450():
    text = ("A" * 449) + "."
    assert len(text) == 450
    assert split_text(text) == [text]


def test_451_characters_split_and_rejoin():
    text = ("Word " * 90) + "!"
    assert len(text) == 451
    parts = split_text(text)
    assert len(parts) >= 2
    assert all(len(part) <= 450 for part in parts)
    assert all(part.endswith(f"(part {index} of {len(parts)})") for index, part in enumerate(parts, start=1))
    assert rejoin(parts) == text


def test_long_fact_splits_under_450_and_rejoins():
    sentence = "The owner wants each project note to start with the decision, then the reason, then the next step. "
    text = (sentence * 16).rstrip()
    assert len(text) >= 1200
    parts = split_text(text)
    assert len(parts) >= 3
    assert all(len(part) <= 450 for part in parts)
    assert all(len(part) < 500 for part in parts)
    assert rejoin(parts) == text
    for index, part in enumerate(parts, start=1):
        assert part.endswith(f"(part {index} of {len(parts)})")


def test_truncation_flags():
    assert looks_truncated("x" * 496) is True
    assert looks_truncated("x" * 450) is False
    long_clean = ("Sentence. " * 80).rstrip()
    assert len(long_clean) > 500
    assert looks_truncated(long_clean) is False
    cut_off = "x" * 520
    assert looks_truncated(cut_off) is True
