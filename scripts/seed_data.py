"""Copy ALL the fake starter data into Firestore (Google's cloud database).

Collections it fills: students, slots, tickets, books, events (from agents/common/fake_data.py).
deploy/deploy.sh runs this on every deploy. Each record is saved under its own ID (like "A1"),
so running it again RESETS the starter records (e.g. A1 is free again) instead of adding copies.
New records made during a demo (like ticket T011) are left alone.

Run it yourself in Cloud Shell (already signed in):
    pip install --user google-cloud-firestore
    python3 scripts/seed_data.py
"""

import importlib.util  # Load a Python file by its path.
import os  # Read the project ID from an environment variable.
from pathlib import Path  # Build file paths.

from google.cloud import firestore  # Google's Firestore library.

ROOT = Path(__file__).resolve().parent.parent  # The project folder.

# Load agents/common/fake_data.py by its path (it imports nothing, so this needs no ADK or MCP).
spec = importlib.util.spec_from_file_location("fake_data", ROOT / "agents/common/fake_data.py")
fake_data = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fake_data)

db = firestore.Client(project=os.environ.get("GOOGLE_CLOUD_PROJECT", "campus-support-agents"))

# collection name in Firestore -> the dictionary of records to put in it.
TABLES = {
    "students": fake_data.STUDENTS,
    "slots": fake_data.SLOTS,
    "tickets": fake_data.TICKETS,
    "books": fake_data.BOOKS,
    "events": fake_data.EVENTS,
}

for name, records in TABLES.items():
    batch = db.batch()  # A batch sends many writes in ONE request (faster than one by one).
    for record_id, record in records.items():
        batch.set(db.collection(name).document(record_id), record)  # .set() = create or overwrite.
    batch.commit()  # Send the batch to Firestore.
    print(f"{name}: {len(records)} records saved")

print("Done. All fake data is in Firestore.")
