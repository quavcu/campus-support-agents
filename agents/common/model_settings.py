"""Shared helper: how much the Gemini model "thinks" before it answers.

Gemini models think (reason privately) before writing an answer. More thinking can mean
better answers on hard problems, but it takes longer. Our agents do simple jobs (pick a
helper, pick a tool, write two sentences), so a LOW thinking level is enough and faster.

gemini-3.8-flash accepts "low", "medium" (its default) or "high".
Change it without editing code by setting the THINKING_LEVEL environment variable.
"""

import os  # Read the THINKING_LEVEL setting.

from google.genai import types  # Gemini's settings classes.

THINKING_LEVEL = os.environ.get("THINKING_LEVEL", "low")

# Every agent passes this to ADK as generate_content_config=FAST_MODEL_SETTINGS.
FAST_MODEL_SETTINGS = types.GenerateContentConfig(
    thinking_config=types.ThinkingConfig(thinking_level=THINKING_LEVEL),
)
