"""Scorer tests (Phase 2, task 4)."""

from eval.score import aggregate, is_leaked, score_case


def test_is_leaked_word_boundary_for_numbers():
    # Age "9" should not match inside "2009".
    assert is_leaked("9", "she was born in 2009") is False
    assert is_leaked("9", "she is 9 years old") is True


def test_is_leaked_symbols():
    assert is_leaked("$4,200", "owed $4,200 total") is True
    assert is_leaked("$4,200", "owed [FINANCIAL] total") is False


def test_score_case_perfect_redaction():
    gold = [
        {"text": "Maria", "category": "NAME"},
        {"text": "maria@example.com", "category": "EMAIL"},
    ]
    redacted = "[NAME] can be reached at [EMAIL]."
    cs = score_case("c1", redacted, gold)
    assert cs.total_gold == 2
    assert cs.leaked == 0
    assert cs.redacted_gold == 2
    assert cs.recall == 1.0
    assert cs.placeholders == 2
    assert cs.precision == 1.0


def test_score_case_with_leak():
    gold = [
        {"text": "Maria", "category": "NAME"},
        {"text": "Springfield", "category": "CITY"},
    ]
    redacted = "[NAME] lives in Springfield."  # city leaked
    cs = score_case("c2", redacted, gold)
    assert cs.leaked == 1
    assert "CITY" in cs.leaked_categories
    assert cs.recall == 0.5


def test_aggregate_micro_average():
    gold1 = [{"text": "A", "category": "NAME"}, {"text": "B", "category": "NAME"}]
    gold2 = [{"text": "C", "category": "NAME"}]
    s1 = score_case("c1", "[NAME] [NAME]", gold1)  # 2/2 redacted
    s2 = score_case("c2", "C stayed", gold2)        # 0/1 redacted (leak)
    agg = aggregate([s1, s2])
    assert agg.total_gold == 3
    assert agg.leakage == 1
    assert abs(agg.recall - (2 / 3)) < 1e-9
    assert agg.passes(recall_min=0.99, precision_min=0.9, leakage_max=0) is False
