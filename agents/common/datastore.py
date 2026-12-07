"""One small storage layer for all our data: Firestore on Cloud Run, memory everywhere else.

Why a layer? The tools (book_slot, create_ticket, search_books...) shouldn't care WHERE data lives.
They call Table methods like .get() and .put(). This file decides:
  - DATA_SOURCE=firestore (set by deploy/deploy.sh on Cloud Run): read/write Firestore, Google's
    cloud database. Data survives restarts, and every service sees the same data.
  - anything else (laptop, tests): a copy of common/fake_data.py in memory. Resets on restart.

Firestore words, in plain terms:
  collection = a folder of records (like one table), e.g. "slots"
  document   = one record in it, found by its ID, e.g. "A1" -> {"advisor": "Dr. Rivera", ...}

Usage:
    slots = Table("slots", fake_data.SLOTS)
    slots.get("A1")          # one record (a dict), or None
    slots.all()              # {id: record, ...}
    slots.put("A1", {...})   # create or replace a record
    slots.claim("A1", "booked_by", "S1001")  # set a field ONLY if it is still empty
"""

import copy  # Deep-copy the starter data, so changes never touch fake_data.py's dictionaries.
import os  # Read DATA_SOURCE and the project ID from environment variables.

USE_FIRESTORE = os.environ.get("DATA_SOURCE", "memory") == "firestore"

_client = None  # The Firestore connection: made on first use, then reused (making one is slow).


def firestore_client():
    """Return the shared Firestore connection, creating it the first time."""
    global _client  # We change the variable defined outside this function.
    if _client is None:
        from google.cloud import firestore  # Imported here, so laptops and tests never need it.

        # No password or key file: on Cloud Run the service's own service account signs in
        # automatically, and it only has the "datastore.user" role (read/write records, nothing else).
        _client = firestore.Client(project=os.environ.get("GOOGLE_CLOUD_PROJECT"))
    return _client


class Table:
    """One collection of records, stored in Firestore or in memory."""

    def __init__(self, name: str, starter: dict[str, dict], client=None):
        self.name = name  # Firestore collection name, like "slots".
        # client: tests pass a fake Firestore here. Otherwise use the real one only if DATA_SOURCE=firestore.
        self.client = client if client is not None else (firestore_client() if USE_FIRESTORE else None)
        self.memory = copy.deepcopy(starter)  # Used only when there's no Firestore.

    def _collection(self):
        return self.client.collection(self.name)  # Firestore: the "folder" for this table.

    def get(self, record_id: str) -> dict | None:
        """Return one record, or None if that ID doesn't exist."""
        if self.client is None:
            return self.memory.get(record_id)
        snapshot = self._collection().document(record_id).get()  # One network call to Firestore.
        return snapshot.to_dict() if snapshot.exists else None

    def all(self) -> dict[str, dict]:
        """Return every record as {id: record}. Fine for our small tables (at most a few dozen)."""
        if self.client is None:
            return self.memory
        return {doc.id: doc.to_dict() for doc in self._collection().stream()}  # Reads the whole folder.

    def put(self, record_id: str, record: dict) -> None:
        """Create or replace one record."""
        if self.client is None:
            self.memory[record_id] = record
        else:
            self._collection().document(record_id).set(record)

    def claim(self, record_id: str, field: str, value) -> str:
        """Set record[field] = value, but ONLY if that field is still empty (None).

        Used for bookings: two students must never get the same slot. In Firestore this runs as
        a "transaction": read and write happen as one step, so nobody can sneak in between.
        Returns "ok", "missing" (no such record) or "taken" (field already has a value).
        """
        if self.client is None:
            record = self.memory.get(record_id)
            if record is None:
                return "missing"
            if record.get(field) is not None:
                return "taken"
            record[field] = value
            return "ok"

        from google.cloud import firestore

        ref = self._collection().document(record_id)

        @firestore.transactional  # Firestore retries this function if the record changed meanwhile.
        def check_and_set(transaction):
            snapshot = ref.get(transaction=transaction)
            if not snapshot.exists:
                return "missing"
            if snapshot.to_dict().get(field) is not None:
                return "taken"
            transaction.update(ref, {field: value})
            return "ok"

        return check_and_set(self.client.transaction())
