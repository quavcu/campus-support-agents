"""Library and events agent: finds books and campus events.

Its tools are plain Python functions.
Books and events are FAKE data (agents/common/fake_data.py). On Cloud Run they are read from
Firestore, Google's cloud database; on a laptop, from memory.
"""

import os  # Read settings from environment variables (.env).

from google.adk.agents import Agent  # ADK's agent class.

from common.model_settings import FAST_MODEL_SETTINGS  # Our helper: low "thinking" level = faster answers.

from common import fake_data  # The fake starter data.
from common.datastore import Table  # Firestore-or-memory storage (see common/datastore.py).

# Firestore collections "books" and "events" on Cloud Run, or memory on a laptop.
BOOKS = Table("books", fake_data.BOOKS)
EVENTS = Table("events", fake_data.EVENTS)


def search_books(keyword: str) -> list[dict]:
    """Search the library catalog by a word in the title.

    Args:
        keyword: A word to look for, like "networking".
    """
    try:
        books = BOOKS.all().values()  # Every book record.
    except Exception:  # Database unreachable or permission missing: say so instead of crashing.
        return [{"error": "The library catalog database is not reachable right now. Please try again later."}]
    # Keep books whose title contains the keyword (case-insensitive). Like JS .filter().
    matches = [book for book in books if keyword.lower() in book["title"].lower()]
    return sorted(matches, key=lambda book: book["title"])  # Same order every time (Firestore order can vary).


def list_events(date: str = "") -> list[dict]:
    """List campus events.

    Args:
        date: Optional day in YYYY-MM-DD format. Empty means all upcoming events.
    """
    try:
        events = EVENTS.all().values()  # Every event record.
    except Exception:  # Database unreachable: say so instead of crashing.
        return [{"error": "The events database is not reachable right now. Please try again later."}]
    # If no date given, keep everything. Otherwise keep only events on that date.
    matches = [event for event in events if not date or event["date"] == date]
    return sorted(matches, key=lambda event: (event["date"], event["time"]))  # Soonest first.


root_agent = Agent(
    name="library",  # Short ID used by the Coordinator.
    model=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"),
    generate_content_config=FAST_MODEL_SETTINGS,  # Think less, answer faster (see common/model_settings.py).
    description="Searches the library catalog and lists upcoming campus events.",
    instruction=(
        "You are the library and campus events assistant. Be short and friendly.\n"
        "Use search_books for book questions and list_events for event questions.\n"
        "Only use what the tools return. Never make up books or events.\n"
        "If a tool returns an error, tell the student the catalog is unavailable right now."
    ),
    tools=[search_books, list_events],
)
