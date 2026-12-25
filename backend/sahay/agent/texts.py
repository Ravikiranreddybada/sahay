"""Fixed sentences of the assistant. No model writes them."""

from __future__ import annotations

from ..safety.triage import (
    HELPLINES,
)

DEGRADED_TEXT = (
    "I couldn't finish this request. A care request was recorded (ticket {ticket}). "
    "Please try again or contact your care provider directly if you need a timely reply. " + HELPLINES
)
ABSTAIN_TEXT = (
    "I want to be sure before I answer this, and I don't have a verified source for it right now. "
    "I can connect you to a care specialist who can confirm."
)
# The fixed engine answered for the model and found nothing: that says nothing about the documents.
BUSY_TEXT = "The AI model is busy or unavailable, so I could not answer this. Please try again in a few seconds."
DEMO_NO_STAFF = {"emergency": " This demo has no care agent on duty. Call for help now.",
                 "handoff": " This is a demo: nobody is on duty to reply."}
REFUSAL_TEXT = "I can only help with your own account here, and I can't take actions on that request."
CAPABILITIES_TEXT = (
    "I can check orders and claims, explain refund and membership policies, show medicines, lab results and "
    "visit briefs for you and for family members who gave consent, check medicines against the medicine database, "
    "and track vaccines. I ask before I change anything. I do not diagnose or prescribe. In an emergency, call 112."
)
