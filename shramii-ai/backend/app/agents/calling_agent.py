"""Agent 1: Calling Agent — simulates outbound confirmation call and classifies customer keypad/voice input."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.core.observability import trace_operation

INITIAL_GREETING = (
    "Hello! This is Shramii Home Appliance Repair. We are calling to confirm your repair visit "
    "scheduled for tomorrow. Press 1 to confirm, 2 to cancel, or 3 to reschedule."
)

DNC_PATTERNS = [
    r"\bdo\s*not\s*call\b",
    r"\bdon'?t\s*call\b",
    r"\bstop\s*calling\b",
    r"\bremove\s*(me|my\s*number)\b",
    r"\bdobara\s*call\s*mat\b",
    r"\bcall\s*mat\s*karna\b",
]


def detect_language(text: str, default: str = "en") -> str:
    if not text:
        return default
    if re.search(r"[\u0900-\u097f]", text):
        return "hi"
    hindi_markers = (
        "mera", "meri", "mujhe", "nahi", "paas", "ghar", "baje", "dopahar",
        "subah", "shaam", "thanda", "karna", "chahiye", "hai", "jalne", "badboo",
        "dobara", "mat", "kal", "karo", "ho raha",
    )
    low = text.lower()
    if sum(1 for tok in hindi_markers if re.search(rf"\b{re.escape(tok)}\b", low)) >= 2:
        return "hi"
    return default


def is_do_not_call_utterance(text: Optional[str]) -> bool:
    if not text:
        return False
    low = text.lower().strip()
    return any(re.search(pat, low) for pat in DNC_PATTERNS)


def run_calling_agent(
    *,
    customer: Dict[str, Any],
    visit: Optional[Dict[str, Any]],
    selected_key: Optional[str],
    customer_reply: Optional[str],
    no_answer: bool,
    already_on_dnc: bool,
    attempt_number: int = 1,
    call_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute Calling Agent logic and classify the customer's initial call response."""
    cid = call_id or f"CALL_{uuid.uuid4().hex[:10].upper()}"
    now_iso = datetime.now(timezone.utc).isoformat()
    lang = detect_language(customer_reply or "", default=customer.get("preferred_language", "en"))

    with trace_operation(
        "calling_agent",
        run_type="chain",
        inputs={
            "customer_id": customer["id"],
            "selected_key": selected_key,
            "no_answer": no_answer,
            "already_on_dnc": already_on_dnc,
        },
    ) as trace:
        if already_on_dnc:
            return {
                "call_id": cid,
                "timestamp": now_iso,
                "greeting": INITIAL_GREETING,
                "selected_key": None,
                "classification": "BLOCKED_DNC",
                "call_outcome": "BLOCKED_DO_NOT_CALL",
                "language": lang,
                "retry_status": "STOPPED_DNC",
                "attempt_number": attempt_number,
                "agent_reply": "Automated call blocked: customer is on the Do Not Call list.",
                "transcript_turns": [
                    {"speaker": "system", "text": "Skipped outbound call because customer is on Do Not Call list."}
                ],
                "trace": trace,
            }

        if is_do_not_call_utterance(customer_reply):
            reply = (
                "Understood. We have added your number to our Do Not Call list and will stop all automated calls immediately."
            )
            return {
                "call_id": cid,
                "timestamp": now_iso,
                "greeting": INITIAL_GREETING,
                "selected_key": selected_key,
                "classification": "DO_NOT_CALL",
                "call_outcome": "DO_NOT_CALL",
                "language": lang,
                "retry_status": "STOPPED_DNC",
                "attempt_number": attempt_number,
                "agent_reply": reply,
                "transcript_turns": [
                    {"speaker": "agent", "text": INITIAL_GREETING},
                    {"speaker": "customer", "text": customer_reply or ""},
                    {"speaker": "agent", "text": reply},
                ],
                "trace": trace,
            }

        if no_answer:
            reply = "Customer did not answer the call. Recorded as NO_ANSWER and scheduled a follow-up retry."
            return {
                "call_id": cid,
                "timestamp": now_iso,
                "greeting": INITIAL_GREETING,
                "selected_key": None,
                "classification": "NO_ANSWER",
                "call_outcome": "NO_ANSWER",
                "language": lang,
                "retry_status": "FOLLOW_UP_SCHEDULED",
                "attempt_number": attempt_number,
                "agent_reply": reply,
                "transcript_turns": [
                    {"speaker": "agent", "text": INITIAL_GREETING},
                    {"speaker": "system", "text": "No answer after ring timeout."},
                ],
                "trace": trace,
            }

        key = (selected_key or "").strip()
        if not key and customer_reply:
            # Infer keypad intent from spoken reply when customer speaks instead of pressing DTMF
            low_rep = customer_reply.lower()
            if re.search(r"\b(cancel|radd|nahi\s*chahiye|mat\s*aao)\b", low_rep):
                key = "2"
            elif re.search(r"\b(reschedule|change\s*(the\s*)?(time|slot|date)|shift|badalna|alag\s*slot)\b", low_rep):
                key = "3"
            else:
                key = "1"

        transcript_turns = [{"speaker": "agent", "text": INITIAL_GREETING}]
        if key or customer_reply:
            cust_line = f"[Pressed {key}] {customer_reply}".strip() if key and customer_reply else (
                f"[Pressed {key}]" if key else (customer_reply or "")
            )
            transcript_turns.append({"speaker": "customer", "text": cust_line})

        if key == "1":
            classification = "CONFIRM"
            call_outcome = "KEY_1_CONFIRM"
            retry_status = "NONE"
            agent_reply = (
                "Thank you for confirming! Please tell me your appliance issue, nearby address landmark, "
                "and preferred time slot so I can verify everything for tomorrow's visit."
            )
        elif key == "2":
            classification = "CANCEL"
            call_outcome = "CANCELLED"
            retry_status = "NONE"
            agent_reply = (
                "Your repair appointment for tomorrow has been cancelled with no fee. "
                "We are releasing the technician slot and checking our waiting list."
            )
        elif key == "3":
            classification = "RESCHEDULE"
            call_outcome = "KEY_3_RESCHEDULE"
            retry_status = "NONE"
            agent_reply = (
                "Sure, we can reschedule your visit. Please share your appliance problem, nearby landmark, "
                "and the 2-hour time slot you prefer (between 10:00 AM and 6:00 PM)."
            )
        else:
            classification = "INVALID_KEY"
            call_outcome = "INVALID_KEY"
            retry_status = "AWAITING_VALID_INPUT"
            agent_reply = (
                f"Sorry, '{key or 'unknown'}' is not a valid option. "
                "Please press 1 to confirm tomorrow's visit, 2 to cancel, or 3 to reschedule."
            )

        transcript_turns.append({"speaker": "agent", "text": agent_reply})
        return {
            "call_id": cid,
            "timestamp": now_iso,
            "greeting": INITIAL_GREETING,
            "selected_key": key or None,
            "classification": classification,
            "call_outcome": call_outcome,
            "language": lang,
            "retry_status": retry_status,
            "attempt_number": attempt_number,
            "agent_reply": agent_reply,
            "transcript_turns": transcript_turns,
            "trace": trace,
        }
