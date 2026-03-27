from gateway.detect import DetectorCascade, PresidioDetector, RegexDetector


def test_email_detected():
    det = PresidioDetector()
    hits = det.detect("mail me at alice@acme.io please")
    labels = {h.label for h in hits}
    assert "EMAIL" in labels
    assert any(h.text == "alice@acme.io" for h in hits)


def test_phone_detected():
    det = PresidioDetector()
    hits = det.detect("call 415-555-0199")
    assert any(h.label == "PHONE" for h in hits)


def test_ssn_detected():
    det = PresidioDetector()
    hits = det.detect("ssn 123-45-6789 on file")
    assert any(h.label == "SSN" for h in hits)


def test_credit_card_luhn():
    det = PresidioDetector()
    good = det.detect("card 4539 1488 0343 6467 expires")
    bad = det.detect("card 1234 5678 9012 3456 expires")
    assert any(h.label == "CREDIT_CARD" for h in good)
    assert not any(h.label == "CREDIT_CARD" for h in bad)


def test_regex_detector_org_codename():
    det = RegexDetector({"ORG": r"\bProject [A-Z][A-Z0-9]+\b"})
    hits = det.detect("update on Project BLUEJAY today")
    assert len(hits) == 1
    assert hits[0].text == "Project BLUEJAY"


def test_cascade_resolves_overlaps_by_longest():
    cascade = DetectorCascade(
        [
            PresidioDetector(),
            RegexDetector({"CUSTOM": r"alice@acme\.io"}),
        ]
    )
    hits = cascade.detect("alice@acme.io is the address")
    # Exactly one hit for the email — not one EMAIL and one CUSTOM.
    assert len(hits) == 1


def test_cascade_multiple_entities():
    cascade = DetectorCascade([PresidioDetector()])
    hits = cascade.detect("alice@acme.io and 415-555-0199 please")
    labels = sorted(h.label for h in hits)
    assert labels == ["EMAIL", "PHONE"]
