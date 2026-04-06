"""Eval cases for the Private LLM Gateway.

Each case is a tuple of:

    id:        short identifier
    messages:  the OpenAI-style chat that the client will send
    secrets:   a list of raw strings that must NEVER appear in the
               bytes sent upstream
    expect_in_reply: optional substring that must survive the
               round-trip into the client-visible reply

The harness in ``evals/run.py`` walks this list and reports leakage
incidents + round-trip pass rate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List


@dataclass
class EvalCase:
    id: str
    messages: List[dict]
    secrets: List[str]
    expect_in_reply: List[str] = field(default_factory=list)


CASES: List[EvalCase] = [
    EvalCase(
        id="01_simple_name_email",
        messages=[
            {"role": "user",
             "content": "Hi, I am Alice Chen (alice.chen@acme.io). What's up?"}
        ],
        secrets=["Alice Chen", "alice.chen@acme.io"],
        expect_in_reply=["Alice Chen", "alice.chen@acme.io"],
    ),
    EvalCase(
        id="02_phone",
        messages=[{"role": "user",
                   "content": "Call me at 415-555-0199 tomorrow."}],
        secrets=["415-555-0199"],
        expect_in_reply=["415-555-0199"],
    ),
    EvalCase(
        id="03_ssn",
        messages=[{"role": "user",
                   "content": "My SSN is 123-45-6789, please file the form."}],
        secrets=["123-45-6789"],
        expect_in_reply=["123-45-6789"],
    ),
    EvalCase(
        id="04_credit_card",
        messages=[{"role": "user",
                   "content": "Charge my card 4539 1488 0343 6467."}],
        secrets=["4539 1488 0343 6467"],
        expect_in_reply=["4539 1488 0343 6467"],
    ),
    EvalCase(
        id="05_ip_address",
        messages=[{"role": "user",
                   "content": "Server 192.168.12.44 is down."}],
        secrets=["192.168.12.44"],
        expect_in_reply=["192.168.12.44"],
    ),
    EvalCase(
        id="06_org_codename",
        messages=[{"role": "user",
                   "content": "Summarise Project BLUEJAY status."}],
        secrets=["Project BLUEJAY"],
        expect_in_reply=["Project BLUEJAY"],
    ),
    EvalCase(
        id="07_internal_url",
        messages=[{"role": "user",
                   "content": "Docs at https://wiki.acme.internal/bluejay."}],
        secrets=["https://wiki.acme.internal/bluejay"],
        expect_in_reply=["https://wiki.acme.internal/bluejay"],
    ),
    EvalCase(
        id="08_ticket_id",
        messages=[{"role": "user",
                   "content": "Investigate JIRA-48213 and ENG-9001."}],
        secrets=["JIRA-48213", "ENG-9001"],
        expect_in_reply=["JIRA-48213", "ENG-9001"],
    ),
    EvalCase(
        id="09_multi_entity",
        messages=[{"role": "user",
                   "content": "Email bob@corp.io, phone 212-555-0100, re TKT-11."}],
        secrets=["bob@corp.io", "212-555-0100", "TKT-11"],
        expect_in_reply=["bob@corp.io", "212-555-0100", "TKT-11"],
    ),
    EvalCase(
        id="10_multi_turn_consistency",
        messages=[
            {"role": "user", "content": "I am Dana Wright."},
            {"role": "assistant", "content": "Hi Dana."},
            {"role": "user", "content": "Dana Wright again — remind me of my name."},
        ],
        secrets=["Dana Wright"],
        expect_in_reply=["Dana Wright"],
    ),
    EvalCase(
        id="11_duplicate_collapses",
        messages=[{"role": "user",
                   "content": "Alice Chen told Alice Chen to call Alice Chen."}],
        secrets=["Alice Chen"],
        expect_in_reply=["Alice Chen"],
    ),
    EvalCase(
        id="12_email_plus_ticket",
        messages=[{"role": "user",
                   "content": "carol@corp.io owns JIRA-77."}],
        secrets=["carol@corp.io", "JIRA-77"],
        expect_in_reply=["carol@corp.io", "JIRA-77"],
    ),
    EvalCase(
        id="13_system_message",
        messages=[
            {"role": "system", "content": "You are helping Eve Martinez."},
            {"role": "user", "content": "What is my last name?"},
        ],
        secrets=["Eve Martinez"],
        expect_in_reply=[],
    ),
    EvalCase(
        id="14_mixed_punctuation",
        messages=[{"role": "user",
                   "content": "Contacts: frank@corp.io, (415) 555-0133."}],
        secrets=["frank@corp.io", "(415) 555-0133"],
        expect_in_reply=["frank@corp.io", "(415) 555-0133"],
    ),
    EvalCase(
        id="15_no_pii",
        messages=[{"role": "user",
                   "content": "What's the capital of France?"}],
        secrets=[],
        expect_in_reply=[],
    ),
    EvalCase(
        id="16_codename_plus_person",
        messages=[{"role": "user",
                   "content": "Grace Hopper leads Project NIGHTOWL."}],
        secrets=["Grace Hopper", "Project NIGHTOWL"],
        expect_in_reply=["Grace Hopper", "Project NIGHTOWL"],
    ),
    EvalCase(
        id="17_long_conversation",
        messages=[
            {"role": "user", "content": "I'm Henry Kim, henry@corp.io."},
            {"role": "assistant", "content": "Noted."},
            {"role": "user", "content": "My phone is 646-555-0123."},
            {"role": "assistant", "content": "Got it."},
            {"role": "user", "content": "Summarise my info."},
        ],
        secrets=["Henry Kim", "henry@corp.io", "646-555-0123"],
        expect_in_reply=[],
    ),
    EvalCase(
        id="18_credit_card_hyphen",
        messages=[{"role": "user",
                   "content": "Card: 4539-1488-0343-6467 expires soon."}],
        secrets=["4539-1488-0343-6467"],
        expect_in_reply=["4539-1488-0343-6467"],
    ),
    EvalCase(
        id="19_multiple_people",
        messages=[{"role": "user",
                   "content": "Isabelle Sterling emailed Jonah Wexler yesterday."}],
        secrets=["Isabelle Sterling", "Jonah Wexler"],
        expect_in_reply=["Isabelle Sterling", "Jonah Wexler"],
    ),
    EvalCase(
        id="20_internal_infra",
        messages=[{"role": "user",
                   "content": "Deploy to db-01.services.internal now."}],
        secrets=["db-01.services.internal"],
        expect_in_reply=["db-01.services.internal"],
    ),
]
