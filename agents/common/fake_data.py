"""ALL the fake starter data for the campus system, in one place.

Every name, ID and record here is MADE UP. No real students or staff.

Where it is used:
  - On Cloud Run, scripts/seed_data.py copies it INTO Firestore (Google's cloud database).
    After that the services read and write Firestore, so new bookings and tickets survive restarts.
  - On a laptop and in tests, common/datastore.py keeps a copy of it in memory instead.
This file imports nothing, so the seed script can load it without installing ADK or MCP.

Each table is a dictionary: key = the record's ID, value = the record (like a JS object of objects).
"""

# Students (fake). ID = "S" + 4 digits. The tools refuse IDs that aren't in this table.
STUDENTS = {
    "S0007": {"name": "Alex Test", "major": "Information Systems", "year": 4},
    "S1001": {"name": "Ava Brooks", "major": "Information Systems", "year": 1},
    "S1002": {"name": "Liam Carter", "major": "Computer Science", "year": 2},
    "S1003": {"name": "Maya Diaz", "major": "Business", "year": 3},
    "S1004": {"name": "Noah Ellis", "major": "Biology", "year": 4},
    "S1005": {"name": "Zoe Foster", "major": "Psychology", "year": 1},
    "S1006": {"name": "Ethan Gray", "major": "Information Systems", "year": 2},
    "S1007": {"name": "Lily Hayes", "major": "Computer Science", "year": 3},
    "S1008": {"name": "Owen Ingram", "major": "Business", "year": 4},
    "S1009": {"name": "Ruby James", "major": "Biology", "year": 1},
    "S1010": {"name": "Leo Kim", "major": "Psychology", "year": 2},
    "S1011": {"name": "Ivy Lopez", "major": "Information Systems", "year": 3},
    "S1012": {"name": "Max Moore", "major": "Computer Science", "year": 4},
    "S1013": {"name": "Nora Price", "major": "Business", "year": 1},
    "S1014": {"name": "Eli Quinn", "major": "Biology", "year": 2},
    "S1015": {"name": "Cora Reed", "major": "Psychology", "year": 3},
    "S1016": {"name": "Jack Stone", "major": "Information Systems", "year": 4},
    "S1017": {"name": "Mia Turner", "major": "Computer Science", "year": 1},
    "S1018": {"name": "Finn Vaughn", "major": "Business", "year": 2},
    "S1019": {"name": "Ella Webb", "major": "Biology", "year": 3},
    "S1020": {"name": "Sam Young", "major": "Psychology", "year": 4},
}

# Advising appointment slots. "booked_by" is None when free, or a student ID when taken.
SLOTS = {
    "A1": {"advisor": "Dr. Rivera", "date": "2026-12-08", "time": "10:00", "booked_by": None},
    "A2": {"advisor": "Dr. Rivera", "date": "2026-12-08", "time": "14:00", "booked_by": None},
    "A3": {"advisor": "Dr. Chen",   "date": "2026-12-09", "time": "09:30", "booked_by": "S0007"},
    "A4": {"advisor": "Dr. Chen",   "date": "2026-12-09", "time": "11:00", "booked_by": None},
    "A5": {"advisor": "Dr. Patel",  "date": "2026-12-10", "time": "13:00", "booked_by": None},
    "A6": {"advisor": "Dr. Patel",  "date": "2026-12-10", "time": "15:30", "booked_by": None},
    # More slots for the next two weeks, so the demo has choices (and some are already taken).
    "A7": {"advisor": "Dr. Okafor", "date": "2026-12-08", "time": "09:00", "booked_by": "S1004"},
    "A8": {"advisor": "Dr. Okafor", "date": "2026-12-08", "time": "11:30", "booked_by": None},
    "A9": {"advisor": "Dr. Rivera", "date": "2026-12-09", "time": "15:00", "booked_by": None},
    "A10": {"advisor": "Dr. Nguyen", "date": "2026-12-09", "time": "16:00", "booked_by": None},
    "A11": {"advisor": "Dr. Chen",   "date": "2026-12-10", "time": "10:30", "booked_by": "S1012"},
    "A12": {"advisor": "Dr. Nguyen", "date": "2026-12-11", "time": "09:00", "booked_by": None},
    "A13": {"advisor": "Dr. Okafor", "date": "2026-12-11", "time": "13:30", "booked_by": None},
    "A14": {"advisor": "Dr. Patel",  "date": "2026-12-11", "time": "15:00", "booked_by": "S1020"},
    "A15": {"advisor": "Dr. Rivera", "date": "2026-12-14", "time": "10:00", "booked_by": None},
    "A16": {"advisor": "Dr. Chen",   "date": "2026-12-14", "time": "14:30", "booked_by": None},
    "A17": {"advisor": "Dr. Nguyen", "date": "2026-12-15", "time": "11:00", "booked_by": "S1007"},
    "A18": {"advisor": "Dr. Patel",  "date": "2026-12-15", "time": "13:00", "booked_by": None},
    "A19": {"advisor": "Dr. Okafor", "date": "2026-12-16", "time": "09:30", "booked_by": None},
    "A20": {"advisor": "Dr. Chen",   "date": "2026-12-16", "time": "16:00", "booked_by": None},
    "A21": {"advisor": "Dr. Rivera", "date": "2026-12-17", "time": "12:00", "booked_by": None},
    "A22": {"advisor": "Dr. Nguyen", "date": "2026-12-18", "time": "10:00", "booked_by": None},
}

# IT help-desk tickets that already exist, so "check my ticket" works right away.
TICKETS = {
    "T001": {"student_id": "S0007", "category": "wifi", "problem": "Wi-Fi drops in dorm B.", "status": "resolved"},
    "T002": {"student_id": "S1001", "category": "email", "problem": "Can't log in to email.", "status": "in_progress"},
    "T003": {"student_id": "S1003", "category": "canvas", "problem": "Canvas course page is blank.", "status": "open"},
    "T004": {"student_id": "S1005", "category": "printing", "problem": "Printer 2 is out of toner.", "status": "resolved"},
    "T005": {"student_id": "S1008", "category": "password", "problem": "Password reset link expired.", "status": "resolved"},
    "T006": {"student_id": "S1010", "category": "wifi", "problem": "New laptop cannot join Wi-Fi.", "status": "in_progress"},
    "T007": {"student_id": "S1012", "category": "email", "problem": "Emails from professors go to spam.", "status": "open"},
    "T008": {"student_id": "S1015", "category": "canvas", "problem": "Quiz timer froze in Canvas.", "status": "in_progress"},
    "T009": {"student_id": "S1018", "category": "other", "problem": "Lab computer 14 won't turn on.", "status": "open"},
    "T010": {"student_id": "S1020", "category": "printing", "problem": "Print credits missing after top-up.", "status": "open"},
}

# Library catalog. Key = the book's call number (its shelf address, unique per book).
BOOKS = {
    "TK5105.5": {"title": "Computer Networking: A Top-Down Approach", "call_number": "TK5105.5", "available": True},
    "TK5105.F6": {"title": "Data Communications and Networking", "call_number": "TK5105.F6", "available": False},
    "Q325.5": {"title": "Hands-On Machine Learning", "call_number": "Q325.5", "available": True},
    "HD38.5": {"title": "Supply Chain Management Basics", "call_number": "HD38.5", "available": True},
    "TK5105.55": {"title": "TCP/IP Illustrated, Volume 1", "call_number": "TK5105.55", "available": True},
    "QA76.585": {"title": "Cloud Computing: Concepts and Practice", "call_number": "QA76.585", "available": False},
    "QA76.73.P98": {"title": "Python Crash Course", "call_number": "QA76.73.P98", "available": True},
    "QA76.9.D3": {"title": "Designing Data-Intensive Applications", "call_number": "QA76.9.D3", "available": True},
    "TK5105.59": {"title": "Network Security Essentials", "call_number": "TK5105.59", "available": False},
    "QA276": {"title": "Introduction to Statistical Learning", "call_number": "QA276", "available": True},
    "TS155": {"title": "Operations Management for Beginners", "call_number": "TS155", "available": True},
    "LB2369": {"title": "Writing a Great Research Paper", "call_number": "LB2369", "available": True},
}

# Campus events. Key = an event ID like "E01".
EVENTS = {
    "E01": {"name": "Resume Workshop", "date": "2026-12-08", "time": "12:00", "place": "Student Center 101"},
    "E02": {"name": "Finals Study Night", "date": "2026-12-09", "time": "18:00", "place": "Main Library"},
    "E03": {"name": "Intro to Cloud Club", "date": "2026-12-10", "time": "17:30", "place": "Engineering Hall 210"},
    "E04": {"name": "Therapy Dogs Study Break", "date": "2026-12-08", "time": "15:00", "place": "Main Library Lobby"},
    "E05": {"name": "Career Fair Prep Session", "date": "2026-12-11", "time": "11:00", "place": "Student Center 204"},
    "E06": {"name": "Late-Night Pancake Breakfast", "date": "2026-12-11", "time": "21:00", "place": "Dining Hall"},
    "E07": {"name": "Research Paper Citation Help", "date": "2026-12-14", "time": "13:00", "place": "Main Library Room 2"},
    "E08": {"name": "Python Coding Meetup", "date": "2026-12-15", "time": "18:00", "place": "Engineering Hall 110"},
    "E09": {"name": "Winter Concert", "date": "2026-12-16", "time": "19:30", "place": "Performing Arts Center"},
    "E10": {"name": "End of Semester Celebration", "date": "2026-12-18", "time": "16:00", "place": "Student Commons"},
}
