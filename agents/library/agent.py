"""Library and events agent: finds books and campus events.

Its tools are plain Python functions with FAKE data, for now.
Later milestone: a Knowledge Base (KB) MCP server can replace this data.
"""

import os  # Read settings from environment variables (.env).

from google.adk.agents import Agent  # ADK's agent class.

from common.model_settings import FAST_MODEL_SETTINGS  # Our helper: low "thinking" level = faster answers.

# Fake library catalog.
BOOKS = [
    {"title": "Computer Networking: A Top-Down Approach", "call_number": "TK5105.5", "available": True},
    {"title": "Data Communications and Networking", "call_number": "TK5105.F6", "available": False},
    {"title": "Hands-On Machine Learning", "call_number": "Q325.5", "available": True},
    {"title": "Supply Chain Management Basics", "call_number": "HD38.5", "available": True},
    {"title": "TCP/IP Illustrated, Volume 1", "call_number": "TK5105.55", "available": True},
    {"title": "Cloud Computing: Concepts and Practice", "call_number": "QA76.585", "available": False},
    {"title": "Python Crash Course", "call_number": "QA76.73.P98", "available": True},
    {"title": "Designing Data-Intensive Applications", "call_number": "QA76.9.D3", "available": True},
    {"title": "Network Security Essentials", "call_number": "TK5105.59", "available": False},
    {"title": "Introduction to Statistical Learning", "call_number": "QA276", "available": True},
    {"title": "Operations Management for Beginners", "call_number": "TS155", "available": True},
    {"title": "Writing a Great Research Paper", "call_number": "LB2369", "available": True},
]

# Fake campus events.
EVENTS = [
    {"name": "Resume Workshop", "date": "2026-12-08", "time": "12:00", "place": "Student Center 101"},
    {"name": "Finals Study Night", "date": "2026-12-09", "time": "18:00", "place": "Main Library"},
    {"name": "Intro to Cloud Club", "date": "2026-12-10", "time": "17:30", "place": "Engineering Hall 210"},
    {"name": "Therapy Dogs Study Break", "date": "2026-12-08", "time": "15:00", "place": "Main Library Lobby"},
    {"name": "Career Fair Prep Session", "date": "2026-12-11", "time": "11:00", "place": "Student Center 204"},
    {"name": "Late-Night Pancake Breakfast", "date": "2026-12-11", "time": "21:00", "place": "Dining Hall"},
    {"name": "Research Paper Citation Help", "date": "2026-12-14", "time": "13:00", "place": "Main Library Room 2"},
    {"name": "Python Coding Meetup", "date": "2026-12-15", "time": "18:00", "place": "Engineering Hall 110"},
    {"name": "Winter Concert", "date": "2026-12-16", "time": "19:30", "place": "Performing Arts Center"},
    {"name": "End of Semester Celebration", "date": "2026-12-18", "time": "16:00", "place": "Student Commons"},
]


def search_books(keyword: str) -> list[dict]:
    """Search the library catalog by a word in the title.

    Args:
        keyword: A word to look for, like "networking".
    """
    # Keep books whose title contains the keyword (case-insensitive). Like JS .filter().
    return [book for book in BOOKS if keyword.lower() in book["title"].lower()]


def list_events(date: str = "") -> list[dict]:
    """List campus events.

    Args:
        date: Optional day in YYYY-MM-DD format. Empty means all upcoming events.
    """
    # If no date given, return everything. Otherwise keep only events on that date.
    return [event for event in EVENTS if not date or event["date"] == date]


root_agent = Agent(
    name="library",  # Short ID used by the Coordinator.
    model=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"),
    generate_content_config=FAST_MODEL_SETTINGS,  # Think less, answer faster (see common/model_settings.py).
    description="Searches the library catalog and lists upcoming campus events.",
    instruction=(
        "You are the library and campus events assistant. Be short and friendly.\n"
        "Use search_books for book questions and list_events for event questions.\n"
        "Only use what the tools return. Never make up books or events."
    ),
    tools=[search_books, list_events],
)
