"""Shared helper: Gemini settings every agent uses (thinking level, time limit, retry).

Gemini models think (reason privately) before writing an answer. More thinking can mean
better answers on hard problems, but it takes longer. Our agents do simple jobs (pick a
helper, pick a tool, write two sentences), so a LOW thinking level is enough and faster.

gemini-3.8-flash accepts "low", "medium" (its default) or "high".
Change it without editing code by setting the THINKING_LEVEL environment variable.

Time limit + retry: in testing, a few Gemini calls hung for 40-97 seconds on Google's side
(no error, just slow). A second try of the same call is usually fast. So each call gets
GEMINI_TIMEOUT_SECONDS (default 20); if Gemini hasn't answered by then, we try ONE more time.
"""

import os  # Read the THINKING_LEVEL setting.

from google.genai import types  # Gemini's settings classes.

THINKING_LEVEL = os.environ.get("THINKING_LEVEL", "low")
GEMINI_TIMEOUT_SECONDS = float(os.environ.get("GEMINI_TIMEOUT_SECONDS", "20"))
GEMINI_ATTEMPTS = 2  # 1 normal try + 1 retry. More would make the student wait too long.

# Every agent passes this to ADK as generate_content_config=FAST_MODEL_SETTINGS.
FAST_MODEL_SETTINGS = types.GenerateContentConfig(
    thinking_config=types.ThinkingConfig(thinking_level=THINKING_LEVEL),
    http_options=types.HttpOptions(
        timeout=int(GEMINI_TIMEOUT_SECONDS * 1000),  # Give up waiting after this long (in milliseconds).
        retry_options=types.HttpRetryOptions(
            attempts=GEMINI_ATTEMPTS,  # A timeout (or a "busy" error like 429/503) gets one retry...
            initial_delay=0.5,  # ...after a short pause (seconds),
            max_delay=2,  # never longer than 2 s.
        ),
    ),
)
