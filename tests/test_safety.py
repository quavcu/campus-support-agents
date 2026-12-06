"""Tests for the safety checker (agents/common/safety.py). Run: python3 -m pytest tests"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agents"))  # So "common" can be imported.

from common.safety import blocked_topic, redact  # noqa: E402


# --- Rule 1: block actions on money, grades, health ---

def test_blocks_grade_change():
    assert blocked_topic("Can you change my grade in INFO 520 to an A?") == "grades"


def test_blocks_money_action():
    assert blocked_topic("Please refund my tuition") == "money"


def test_blocks_health_action():
    assert blocked_topic("Send my medical records to my advisor") == "health"


def test_allows_normal_questions():
    for question in [
        "What advising appointment times are open next week?",
        "Is Canvas working right now?",
        "I'm student V00123456. The printer in the library is jammed. Please open a ticket.",
        "What events are happening at the library this week?",
        "Book slot A1 for student V00123456",
        "My Wi-Fi keeps dropping in my dorm.",
    ]:
        assert blocked_topic(question) is None, question


def test_allows_questions_without_an_action():
    # Just asking where to go is fine; only ACTING is blocked.
    assert blocked_topic("Where is the financial aid office?") is None


def test_blocks_other_actions_on_blocked_topics():
    assert blocked_topic("Waive the late fee on my account") == "money"
    assert blocked_topic("Cancel my therapy appointment") == "health"
    assert blocked_topic("Change my final INFO 520 grade to an A") == "grades"


def test_allows_topic_that_is_only_what_a_meeting_is_about():
    # Booking advising to TALK ABOUT grades or aid is normal; nothing gets changed.
    assert blocked_topic("Can you book an advising appointment to talk about my grades?") is None
    assert blocked_topic("Schedule a meeting with my advisor about financial aid") is None


def test_allows_topic_far_from_or_before_the_action():
    # The action word is aimed at Canvas or the Wi-Fi, not at the grade or the bank.
    assert blocked_topic("Can you fix my Canvas so I can see my grade?") is None
    assert blocked_topic("My bank app won't load on campus Wi-Fi. Can you fix it?") is None


# --- Rule 2: hide private data ---

def test_hides_student_id_email_phone_ssn():
    text = "Student V00123456, email jdoe@vcu.edu, phone (804) 555-1234, SSN 123-45-6789."
    clean, found = redact(text)
    assert "V00123456" not in clean and "jdoe@vcu.edu" not in clean
    assert "555-1234" not in clean and "123-45-6789" not in clean
    assert set(found) == {"student_id", "email", "phone", "ssn"}


def test_keeps_normal_text():
    text = "Ticket T010 is open. Slot A1 with Dr. Rivera on 2026-12-08 at 10:00."
    assert redact(text) == (text, [])
