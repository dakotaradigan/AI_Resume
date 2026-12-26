"""User-facing messages and shared literals."""

SITE_URL = "https://www.dakotaradigan.io"

IP_DAILY_LIMIT_MESSAGE = (
    "This network has reached today's question limit. Please come back "
    "tomorrow, or email dakotaradigan@gmail.com."
)

# The whole reply to a message the input check stopped (app/input_check.py).
# It says so, and says what to do, because the check can be wrong.
BLOCKED_REPLY = (
    "The safety check on this site stopped that message, so I can't answer it. "
    "If that was a mistake, please try other words. I'm happy to talk about "
    "Dakota's work, projects, and skills."
)

BLOCKED_LIMIT_MESSAGE = (
    "The safety check stopped too many messages from this network today, so the "
    "chat is paused here until tomorrow. You can still email "
    "dakotaradigan@gmail.com."
)

BUSY_MESSAGE = (
    "Lots of interest today! The AI assistant is taking a quick break. "
    "Feel free to reach out directly at dakotaradigan@gmail.com or connect on LinkedIn. "
    "We'll be back soon!"
)

GENERIC_CHAT_ERROR = "Unable to process chat right now. Please try again soon."

JD_BUSY_MESSAGE = (
    "Fit analyses are paused for today because of high demand. The chat still "
    "works, or email dakotaradigan@gmail.com about the role."
)
JD_LIMIT_MESSAGE = (
    "This network has reached today's fit analysis limit. Please come back "
    "tomorrow, or email dakotaradigan@gmail.com about the role."
)

# Neutral placeholder stored in history for a completed fit analysis (the raw
# JD is never persisted). Brief mode is gated by a server-owned metadata flag
# (SessionStore.mark_jd_analysis), not by scanning history for this string.
JD_SENTINEL = "[jd-analysis]"
