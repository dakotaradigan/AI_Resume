"""User-facing messages and shared literals."""

SITE_URL = "https://www.dakotaradigan.io"

CHAT_LIMIT_MESSAGE = (
    "You've reached the free chat limit. To continue, enter the password "
    "Dakota shared with you, or email dakotaradigan@gmail.com."
)

# 403 so the frontend shows the same password-unlock form as the free-chat wall:
# once unlocked, the visitor gets the higher daily cap for unlocked visitors.
IP_DAILY_LIMIT_MESSAGE = (
    "This network has reached today's free limit. To keep going, enter the "
    "password Dakota shared with you, or email dakotaradigan@gmail.com."
)

# 429, not 403: this visitor already has the password, so the unlock form
# would be a dead end.
UNLOCKED_DAILY_LIMIT_MESSAGE = (
    "That's a lot of questions for one day! Please come back tomorrow, or "
    "email dakotaradigan@gmail.com."
)

# The whole reply to a message the input check stopped (app/input_check.py).
# It says so, and says what to do, because the check can be wrong.
BLOCKED_REPLY = (
    "The safety check on this site stopped that message, so I can't answer it. "
    "If that was a mistake, please try other words. I'm happy to talk about "
    "Dakota's work, projects, and skills."
)

# 403 so the page shows the password form, like the per-IP cap above.
BLOCKED_LIMIT_MESSAGE = (
    "The safety check stopped too many messages from this network today, so the "
    "chat is paused here until tomorrow. To keep going, enter the password "
    "Dakota shared with you, or email dakotaradigan@gmail.com."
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
    "You've used today's free fit analyses. Enter the password Dakota shared "
    "with you for more, or email dakotaradigan@gmail.com about the role."
)

# Neutral placeholder stored in history for a completed fit analysis (the raw
# JD is never persisted). Brief mode is gated by a server-owned metadata flag
# (SessionStore.mark_jd_analysis), not by scanning history for this string.
JD_SENTINEL = "[jd-analysis]"
