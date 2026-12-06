"""Shared helper: the SAFETY CHECKER. Rules enforced in code, not just asked of the AI model.

The models are told the rules in their instructions, but a model can make mistakes.
These checks run on every message, so the rules hold even if a model slips.

Rule 1 (input):  block requests to ACT on money, grades, or health.
                 The Coordinator answers with a fixed refusal; no AI model or helper agent runs.
Rule 2 (output): private data never leaves the system in an answer.
                 Student IDs, email addresses, phone numbers and SSN-like numbers are
                 replaced with [hidden] before the student sees the text.

Both rules are plain Python (regular expressions), so they're fast, cost nothing,
and are tested in tests/test_safety.py.
"""

import json  # Write one log line as JSON (Cloud Logging reads it).
import re  # Regular expressions: patterns that find text like "V00123456" or "a@b.com".

# ---------------------------------------------------------------------------
# Rule 1: block actions on money, grades, health
# ---------------------------------------------------------------------------

# Words that mean "do something" (change, pay, ...). \b = word boundary, so "pay" doesn't match "paycheck".
ACTION_WORDS = (
    r"\b(change|changing|update|raise|fix|edit|modify|pay|paying|refund|transfer|charge|waive"
    r"|drop|send|prescribe|book|schedule|cancel)\b"
)

# Topics our agents must never act on.
BLOCKED_TOPICS = {
    "grades": r"\b(grade|grades|gpa|transcript|score)\b",
    "money": r"\b(tuition|payment|refund|fee|fees|bill|billing|financial aid|scholarship|money|bank)\b",
    "health": r"\b(health|medical|medicine|medication|prescription|diagnosis|therapy|counseling|doctor)\b",
}

# The topic must come SOON after the action word to count as "the thing being changed".
# 4 words is enough for "change MY FINAL INFO 520 grade" but not for long, unrelated sentences.
MAX_WORDS_BETWEEN = 4

# Words that mean the topic is just what a meeting is ABOUT, not the thing being changed.
# "Book an appointment to talk ABOUT my grades" is a normal advising request, so it's allowed.
ABOUT_WORDS = r"\b(about|regarding|discuss|discussing)\b"

REFUSAL = (
    "Sorry, campus support agents can't make changes to {topic}. "
    "Please contact the right office directly: the Registrar for grades, "
    "Student Accounts or Financial Aid for money, and Student Health for health."
)


def blocked_topic(text: str) -> str | None:
    """Return "grades", "money" or "health" if the text asks to ACT on one; otherwise None.

    It blocks only when an action word is followed closely by a blocked topic:
        "Change my grade to an A"                          -> "grades"  (change ... grade)
        "When is the library open?"                        -> None      (no action word)
        "Book an appointment to talk about my grades"      -> None      ("about": just the meeting's topic)
        "My bank app won't load. Can you fix it?"          -> None      (topic comes BEFORE the action)
    """
    lower = text.lower()
    for action in re.finditer(ACTION_WORDS, lower):  # Look at every action word in the text.
        after = lower[action.end():]  # The text that comes after this action word.
        # Keep only the next few words: (MAX_WORDS_BETWEEN + 1) words, plus 1 for two-word topics.
        nearby = " ".join(re.findall(r"[\w']+", after)[: MAX_WORDS_BETWEEN + 2])
        for topic, pattern in BLOCKED_TOPICS.items():
            match = re.search(pattern, nearby)
            if match and not re.search(ABOUT_WORDS, nearby[: match.start()]):  # Topic is the target.
                return topic
    return None


# ---------------------------------------------------------------------------
# Rule 2: hide private data in answers
# ---------------------------------------------------------------------------

PRIVATE_PATTERNS = {
    "student_id": r"\bV\d{8}\b",  # VCU-style student IDs: V + 8 digits, like V00123456 (ours are fake).
    "email": r"\b[\w.+-]+@[\w-]+(\.[\w-]+)+\b",  # name@school.edu
    "ssn": r"\b\d{3}-\d{2}-\d{4}\b",  # 123-45-6789
    "phone": r"(\+1[ -]?)?\(?\b\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}\b",  # (804) 555-1234, 804.555.1234
}


def redact(text: str) -> tuple[str, list[str]]:
    """Replace private data with [hidden]. Returns (clean text, kinds of data that were hidden).

    Example: "Ticket for V00123456, email student@vcu.edu" -> ("Ticket for [hidden], email [hidden]",
                                                        ["student_id", "email"])
    """
    found = []
    for kind, pattern in PRIVATE_PATTERNS.items():
        text, count = re.subn(pattern, "[hidden]", text)  # subn = substitute and count.
        if count:
            found.append(kind)
    return text, found


def log_safety(service: str, rule: str, detail: str) -> None:
    """Write one "safety" log line (shows up in Cloud Logging as jsonPayload.event="safety")."""
    print(json.dumps({"severity": "NOTICE", "event": "safety", "service": service,
                      "rule": rule, "detail": detail, "message": f"safety {rule}: {detail}"}), flush=True)
