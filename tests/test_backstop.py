"""Deterministic backstop tests (Phase 2, task 1 verify).

These assert the regex layer catches structured PII the model might miss, and
that it never re-redacts existing placeholders.
"""

from src.story_bank.redact import apply_backstop
from src.story_bank.schema import DetectionSource, PIICategory


def _categories(detections):
    return {d.category for d in detections}


def test_backstop_catches_email():
    text, dets = apply_backstop("Reach me at jane.doe@example.com today.")
    assert "[EMAIL]" in text
    assert "jane.doe@example.com" not in text
    assert PIICategory.EMAIL in _categories(dets)
    assert all(d.source == DetectionSource.BACKSTOP for d in dets)


def test_backstop_catches_phone_formats():
    for phone in ["(217) 555-0143", "312-555-0199", "555.867.5309", "+1 415 555 1234"]:
        text, dets = apply_backstop(f"Call {phone} now.")
        assert "[PHONE]" in text, phone
        assert phone not in text, phone


def test_backstop_catches_ssn_and_case_id():
    text, dets = apply_backstop("SSN 412-55-9832 and file HH-2026-00417.")
    assert "412-55-9832" not in text
    assert "HH-2026-00417" not in text
    assert PIICategory.ID in _categories(dets)


def test_backstop_catches_street_address():
    text, _ = apply_backstop("She lives at 482 Maple Street, Apartment 3B.")
    assert "[ADDRESS]" in text
    assert "Maple Street" not in text


def test_backstop_catches_url_and_handle():
    text, _ = apply_backstop("See www.example.org and follow @diego_helps please.")
    assert "www.example.org" not in text
    assert "@diego_helps" not in text
    assert text.count("[URL_HANDLE]") == 2


def test_backstop_keyword_id_requires_a_digit():
    # Plain words that merely start with a keyword must NOT be redacted as IDs.
    text, dets = apply_backstop(
        "A caseworker reviewed his case reference and updated the file notes."
    )
    assert "[ID]" not in text
    assert "caseworker" in text
    assert PIICategory.ID not in _categories(dets)

    # But a real keyword-prefixed identifier is still caught.
    text2, dets2 = apply_backstop("His case #A12345 is open.")
    assert "A12345" not in text2
    assert PIICategory.ID in _categories(dets2)


def test_backstop_does_not_touch_existing_placeholders():
    original = "[NAME] lives in [CITY] and is healthy."
    text, dets = apply_backstop(original)
    assert text == original
    assert dets == []
