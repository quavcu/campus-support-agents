"""Tests for common/datastore.py, the Firestore-or-memory storage layer. Run: python3 -m pytest tests

No cloud needed: we pass a tiny FAKE Firestore that keeps documents in a dictionary,
and check that Table reads and writes through it the same way it would with the real one.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "agents"))  # So "common" can be imported.
from common import fake_data  # noqa: E402
from common.datastore import Table  # noqa: E402


# --- A tiny fake Firestore: only the few calls Table uses ---

class FakeSnapshot:
    def __init__(self, doc_id, data):
        self.id, self._data, self.exists = doc_id, data, data is not None

    def to_dict(self):
        return dict(self._data)  # A copy, like Firestore gives you.


class FakeDocument:
    def __init__(self, store, doc_id):
        self.store, self.id = store, doc_id

    def get(self):
        return FakeSnapshot(self.id, self.store.get(self.id))

    def set(self, data):
        self.store[self.id] = dict(data)


class FakeCollection:
    def __init__(self, store):
        self.store = store

    def document(self, doc_id):
        return FakeDocument(self.store, doc_id)

    def stream(self):
        return [FakeSnapshot(doc_id, data) for doc_id, data in self.store.items()]


class FakeFirestore:
    def __init__(self):
        self.collections = {}  # collection name -> {document id: data}

    def collection(self, name):
        return FakeCollection(self.collections.setdefault(name, {}))


# --- Tests ---

def test_table_reads_and_writes_through_firestore():
    db = FakeFirestore()
    books = Table("books", {}, client=db)
    books.put("QA276", fake_data.BOOKS["QA276"])
    assert db.collections["books"]["QA276"]["title"] == "Introduction to Statistical Learning"  # Saved in "Firestore".
    assert books.get("QA276")["call_number"] == "QA276"
    assert books.get("NOPE") is None
    assert list(books.all()) == ["QA276"]


def test_memory_table_never_changes_the_starter_data():
    slots = Table("slots", fake_data.SLOTS)  # No client and no DATA_SOURCE: memory mode.
    assert slots.claim("A1", "booked_by", "S1001") == "ok"
    assert slots.claim("A1", "booked_by", "S1002") == "taken"
    assert slots.claim("Z9", "booked_by", "S1001") == "missing"
    assert fake_data.SLOTS["A1"]["booked_by"] is None  # The starter data itself is untouched.


def test_fake_data_ids_follow_our_formats():
    import re
    assert all(re.fullmatch(r"S\d{4}", sid) for sid in fake_data.STUDENTS)
    assert all(re.fullmatch(r"T\d{3}", tid) for tid in fake_data.TICKETS)
    # Every booked slot and every ticket belongs to a student who exists.
    owners = [s["booked_by"] for s in fake_data.SLOTS.values() if s["booked_by"]]
    owners += [t["student_id"] for t in fake_data.TICKETS.values()]
    assert all(owner in fake_data.STUDENTS for owner in owners)
