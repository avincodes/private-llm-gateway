from gateway.detect import Entity
from gateway.substitute import SubstitutionEngine


def test_roundtrip_single_entity():
    eng = SubstitutionEngine()
    text = "hello alice@acme.io"
    ents = [Entity(start=6, end=19, label="EMAIL", text="alice@acme.io")]
    cleaned = eng.substitute(text, ents)
    assert "alice@acme.io" not in cleaned
    assert "<EMAIL_1>" in cleaned
    assert eng.reverse(cleaned) == text


def test_consistency_same_entity_same_placeholder():
    eng = SubstitutionEngine()
    text = "Alice Chen told Alice Chen"
    ents = [
        Entity(start=0, end=10, label="PERSON", text="Alice Chen"),
        Entity(start=16, end=26, label="PERSON", text="Alice Chen"),
    ]
    cleaned = eng.substitute(text, ents)
    assert cleaned.count("<PERSON_1>") == 2
    assert "<PERSON_2>" not in cleaned


def test_multiple_labels_get_separate_counters():
    eng = SubstitutionEngine()
    text = "alice@acme.io and bob@acme.io about Project BLUEJAY"
    ents = [
        Entity(start=0, end=13, label="EMAIL", text="alice@acme.io"),
        Entity(start=18, end=29, label="EMAIL", text="bob@acme.io"),
        Entity(start=36, end=51, label="ORG", text="Project BLUEJAY"),
    ]
    cleaned = eng.substitute(text, ents)
    assert "<EMAIL_1>" in cleaned
    assert "<EMAIL_2>" in cleaned
    assert "<ORG_1>" in cleaned
    assert eng.reverse(cleaned) == text


def test_reverse_handles_double_digit_suffixes():
    eng = SubstitutionEngine()
    # Force 11 distinct placeholders with the PERSON label.
    ents = [
        Entity(start=i, end=i + 1, label="PERSON", text=chr(ord("A") + i))
        for i in range(11)
    ]
    text = "".join(chr(ord("A") + i) for i in range(11))
    cleaned = eng.substitute(text, ents)
    assert "<PERSON_11>" in cleaned
    assert eng.reverse(cleaned) == text


def test_no_entities_is_noop():
    eng = SubstitutionEngine()
    assert eng.substitute("nothing to hide", []) == "nothing to hide"
    assert eng.reverse("nothing to hide") == "nothing to hide"


def test_mapping_is_per_instance():
    a = SubstitutionEngine()
    b = SubstitutionEngine()
    ent = [Entity(start=0, end=5, label="PERSON", text="Alice")]
    a.substitute("Alice", ent)
    assert len(a) == 1
    assert len(b) == 0
