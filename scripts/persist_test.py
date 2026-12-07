"""Live test: data is in Firestore, so a booking and a ticket survive a service restart.

Run it in Cloud Shell, from the project folder, while the chat-page proxy is running:
    gcloud run services proxy coordinator --region us-east4 --port 8080 &
    python3 scripts/persist_test.py

Steps: book slot A2 and open a ticket through the chat -> restart calendar-mcp and tickets-mcp
(a new revision = fresh containers with empty memory) -> ask again: the booking and ticket are still there.
At the end, A2 is set free again so the demo starts clean.
"""

import os  # Read the project ID.
import re  # Find the ticket ID (like "T011") in an answer.
import subprocess  # Run gcloud commands.
import time  # Stamp the restart.

from google.cloud import firestore  # Read the database directly, to double-check.

from live_test import TIMED_OUT, ask, new_chat  # Reuse the chat helpers from the main live test.

db = firestore.Client(project=os.environ.get("GOOGLE_CLOUD_PROJECT", "campus-support-agents"))


def restart(service: str) -> None:
    """Make Cloud Run start brand-new containers for this service (changing an env var = new revision)."""
    subprocess.run(["gcloud", "run", "services", "update", service, "--region", "us-east4", "--quiet",
                    "--update-env-vars", f"RESTARTED_AT={int(time.time())}"], check=True)


def show(label: str, result: dict) -> None:
    print(f"\n[{label}] {result['seconds']} s, helpers={result['helpers']}\n  {result['answer'][:300]}")


chat = new_chat()
booked = ask(chat, "I'm student S1001. Please book advising slot A2.")
show("1. Book A2", booked)
ticket = ask(chat, "I'm student S1002. My Canvas page won't load. Please open an IT ticket.")
show("2. Open ticket", ticket)
found = re.search(r"\bT\d{3}\b", ticket["answer"])
ticket_id = found.group(0) if found else None

print("\n3. Restarting calendar-mcp and tickets-mcp (fresh containers)...")
restart("calendar-mcp")
restart("tickets-mcp")

chat = new_chat()
slots = ask(chat, "What advising slots are open on 2026-12-08?")
show("4. Open slots after restart", slots)
status = ask(chat, f"What's the status of ticket {ticket_id}?")
show("5. Ticket after restart", status)
books = ask(chat, "Does the library have any books about networking?")
show("6. Books (read from Firestore)", books)

a2 = db.collection("slots").document("A2").get().to_dict()
saved_ticket = db.collection("tickets").document(ticket_id).get().to_dict() if ticket_id else None
print("\nFirestore slots/A2 booked_by:", a2.get("booked_by"))
print("Firestore tickets/" + str(ticket_id) + ":", saved_ticket and saved_ticket.get("status"))

checks = {
    "A2 booked in Firestore": a2.get("booked_by") == "S1001",
    "A2 no longer listed as open": "A2" not in slots["answer"] and "A1" in slots["answer"],
    "ticket saved in Firestore": bool(saved_ticket),
    "ticket found after restart": bool(ticket_id) and ticket_id in status["answer"] and TIMED_OUT not in status["answer"],
    "books found": "Networking" in books["answer"],
}
for name, ok in checks.items():
    print(("PASS " if ok else "FAIL ") + name)

db.collection("slots").document("A2").update({"booked_by": None})  # Free A2 again for the demo.
print("\nA2 is free again.")
