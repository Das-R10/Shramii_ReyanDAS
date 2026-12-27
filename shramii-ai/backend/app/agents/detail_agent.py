"""Agent 2: Detail Collection Agent — Hindi/English structured JSON extraction with LangChain & demo fallback."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from app.agents.calling_agent import detect_language, is_do_not_call_utterance
from app.core.config import get_settings
from app.core.observability import trace_operation
from app.schemas.domain import ExtractedRepairDetails, TimeSlot

URGENT_PATTERNS = [
    ("burning smell", r"\bburning\s*(smell|odour|odor)?\b|\bsmell\w*\s+burning\b"),
    ("smoke", r"\bsmoke\b|\bsmoking\b|\bdhuan\b"),
    ("sparks", r"\bspark(s|ing)?\b|\bchingari\b"),
    ("electrical shock", r"\b(electric(al)?\s*shock|current\s*lag|shock\s*lag|bijli\s*ka\s*jhatka)\b"),
    ("gas leakage", r"\bgas\s*leak(age|ing)?\b|\bgas\s*(ki\s*)?(badboo|smell)\b"),
    ("burning smell (hi)", r"\bjalne\s*ki\s*(badboo|smell|gandh)\b|\bjal\s*raha\b"),
]

CONTRADICTION_PATTERNS = [
    r"\b(will\s+not|won'?t|not)\s+be\s+(at\s+)?home\b",
    r"\bnot\s+available\b",
    r"\bout\s+of\s+(town|station)\b",
    r"\bghar\s*(par|pe)\s*nahi\b",
    r"\bnahi\s*(rahunga|rahungi|ho\s*paunga)\b",
    r"\bcancel\s+kar\b",
]

VAGUE_TIME_PATTERNS = [
    r"\bafter\s+lunch\b",
    r"\bsometime\b",
    r"\bmaybe\b",
    r"\banytime\b",
    r"\bwhenever\b",
    r"\bshaam\s*ko\s*(kabhi|dekh)\b",
    r"\bdopahar\s*ke\s*baad\s*(kabhi)?\b",
    r"\bsubah\s*kabhi\b",
    r"\bin\s+the\s+(morning|afternoon|evening)\b",
]

KNOWLEDGE_QUESTION_PATTERNS = [
    r"\bhow\s+much\b.*\b(cost|charge|price|repair|bill)\b",
    r"\b(repair|fix)\s+cost\b",
    r"\bkitna\s*(kharcha|paisa|charge|cost|lagega)\b",
    r"\bwhich\s+appliances\b",
    r"\bhow\s+long\s+does\s+a\s+repair\b",
    r"\bwhat\s+happens\s+if\s+i\s+cancel\b",
    r"\bhow\s+can\s+i\s+reschedule\b",
]

APPLIANCE_SYNONYMS = {
    "washing_machine": ["washing machine", "washer", "kapde dhone ki machine"],
    "refrigerator": ["refrigerator", "fridge", "freezer"],
    "air_conditioner": ["air conditioner", "split ac", "window ac", "ac"],
    "microwave": ["microwave", "oven"],
    "water_purifier": ["water purifier", "ro purifier", "ro", "purifier"],
    "geyser": ["geyser", "water heater"],
}


def _to_24h(hour: int, meridiem: Optional[str], context_text: str) -> int:
    if meridiem:
        m = meridiem.lower()
        if m == "pm" and hour < 12:
            return hour + 12
        if m == "am" and hour == 12:
            return 0
        return hour
    low = context_text.lower()
    if any(k in low for k in ("dopahar", "afternoon", "evening", "shaam", "pm")):
        if 1 <= hour <= 7:
            return hour + 12
    # Business hours heuristic (10:00-18:00): 1..6 means 13..18
    if 1 <= hour <= 6:
        return hour + 12
    return hour


def _extract_time_slot(text: str) -> Optional[TimeSlot]:
    low = text.lower()
    # Match "2 PM to 4 PM", "12 se 2 baje", "14:00 to 16:00", "10 to 12", "12-2 pm"
    pattern = re.compile(
        r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s*(?:to|-|se)\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?",
        re.IGNORECASE,
    )
    match = pattern.search(low)
    if not match:
        return None
    h1 = int(match.group(1))
    m1 = int(match.group(2) or 0)
    mer1 = match.group(3)
    h2 = int(match.group(4))
    m2 = int(match.group(5) or 0)
    mer2 = match.group(6) or mer1

    if h1 > 23 or h2 > 23 or m1 > 59 or m2 > 59:
        return None

    h1_24 = _to_24h(h1, mer1, low)
    h2_24 = _to_24h(h2, mer2, low)
    if h2_24 <= h1_24 and h2_24 < 12:
        h2_24 += 12

    if h2_24 <= h1_24:
        return None

    return TimeSlot(start=f"{h1_24:02d}:{m1:02d}", end=f"{h2_24:02d}:{m2:02d}")


def _extract_appliance(text: str) -> Optional[str]:
    low = text.lower()
    for canonical, terms in APPLIANCE_SYNONYMS.items():
        for term in terms:
            if re.search(rf"\b{re.escape(term)}\b", low):
                return canonical
    return None


def _extract_landmark(text: str) -> Optional[str]:
    # English: "near City Mall", "opposite Railway Station", "behind Central Bank"
    en_match = re.search(
        r"\b(near|opposite|behind|beside|next to)\s+([a-z0-9][a-z0-9\s\-]{1,45}?)(?=[.,;\n]|\band\b|\bi\s+prefer\b|\bslot\b|$)",
        text,
        re.IGNORECASE,
    )
    if en_match:
        prep = en_match.group(1).capitalize()
        place = en_match.group(2).strip(" .,-")
        if place:
            return f"{prep} {place}"

    # Hindi: "railway station ke paas", "city mall ke samne"
    hi_match = re.search(
        r"(?:mera\s+ghar\s+|ghar\s+)?([a-z0-9\u0900-\u097f][a-z0-9\u0900-\u097f\s\-]{1,45}?)\s+(ke\s+paas|ke\s+samne|ke\s+peeche)",
        text,
        re.IGNORECASE,
    )
    if hi_match:
        place = hi_match.group(1).strip(" .,-")
        rel = hi_match.group(2).lower()
        prefix = "Near" if "paas" in rel else ("Opposite" if "samne" in rel else "Behind")
        if place:
            return f"{prefix} {place.title() if place.isascii() else place}"

    return None


def _extract_problem_description(text: str, appliance: Optional[str]) -> Optional[str]:
    if not text.strip():
        return None
    sentences = [s.strip() for s in re.split(r"[.!?।\n]+", text) if s.strip()]
    kept: List[str] = []
    for sent in sentences:
        low = sent.lower()
        # Skip pure address/slot/question sentences
        if re.search(r"\b(my house is|mera ghar|i prefer|mujhe\s+.*slot|slot chahiye)\b", low) and not any(
            w in low for w in ("noise", "cool", "thanda", "leak", "burn", "smoke", "spark", "shock", "broken", "not ", "nahi", "issue", "problem", "trip", "heat")
        ):
            continue
        if any(w in low for w in ("noise", "cool", "thanda", "leak", "burn", "smoke", "spark", "shock", "broken", "not ", "nahi", "issue", "problem", "trip", "heat", "spin", "drain", "smell", "sound", "warm")):
            kept.append(sent)
    if kept:
        return "; ".join(kept)[:240]
    if appliance:
        return text.strip()[:160]
    return None


def _deterministic_extract(
    *,
    conversation_text: str,
    selected_key: Optional[str],
    existing_visit: Optional[Dict[str, Any]],
) -> ExtractedRepairDetails:
    lang = detect_language(conversation_text, default=(existing_visit or {}).get("language", "en"))
    low = conversation_text.lower()

    urgent_hits = [label for label, pat in URGENT_PATTERNS if re.search(pat, low)]
    is_urgent = len(urgent_hits) > 0

    dnc_req = is_do_not_call_utterance(conversation_text)
    contradiction = (selected_key == "1") and any(re.search(pat, low) for pat in CONTRADICTION_PATTERNS)
    is_question = any(re.search(pat, low) for pat in KNOWLEDGE_QUESTION_PATTERNS) or ("?" in conversation_text and any(k in low for k in ("cost", "price", "charge", "how much", "which appliances", "cancel", "reschedule", "how long")))

    slot = _extract_time_slot(conversation_text)
    vague_match = next((m.group(0) for pat in VAGUE_TIME_PATTERNS if (m := re.search(pat, low))), None)
    vague_time = (slot is None) and (vague_match is not None)

    appliance = _extract_appliance(conversation_text) or (existing_visit or {}).get("appliance_type")
    landmark = _extract_landmark(conversation_text)
    problem = _extract_problem_description(conversation_text, appliance)

    # IMPORTANT: Never invent missing address/landmark or time slot from existing_visit if the user didn't confirm or if we're testing partial extraction;
    # however if the user pressed 1 with no extra text at all, existing visit fields remain on the visit record while we note what was collected from conversation.
    missing: List[str] = []
    if not appliance:
        missing.append("appliance_type")
    if not problem:
        missing.append("problem_description")
    if not landmark:
        missing.append("address_landmark")
    if slot is None:
        missing.append("preferred_time_slot")

    requires_human = is_urgent or contradiction or is_question or vague_time
    confidence = 0.95 if not missing and not requires_human else (0.45 if vague_time or contradiction else 0.72)

    return ExtractedRepairDetails(
        appliance_type=appliance,
        problem_description=problem,
        address_landmark=landmark,
        preferred_time_slot=slot,
        language="hi" if lang == "hi" else "en",
        urgency="urgent" if is_urgent else "normal",
        confidence=confidence,
        missing_fields=missing,
        requires_human=requires_human,
        contradiction_detected=contradiction,
        vague_time_detected=vague_time,
        vague_time_phrase=vague_match,
        urgent_keywords_found=urgent_hits,
        do_not_call_requested=dnc_req,
        is_knowledge_question=is_question,
        knowledge_question=conversation_text.strip() if is_question else None,
        extraction_mode="deterministic_demo",
    )


def run_detail_collection_agent(
    *,
    conversation_turns: List[str],
    selected_key: Optional[str],
    existing_visit: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Extract structured repair details from Hindi/English natural language across turns."""
    settings = get_settings()
    combined_text = " ".join(t.strip() for t in conversation_turns if t and t.strip()).strip()

    with trace_operation(
        "detail_collection_agent",
        run_type="chain",
        inputs={"combined_text": combined_text, "selected_key": selected_key},
    ) as trace:
        # Always compute deterministic safety/semantic baseline first so urgent/DNC/vague checks are guaranteed
        baseline = _deterministic_extract(
            conversation_text=combined_text,
            selected_key=selected_key,
            existing_visit=existing_visit,
        )

        extracted = baseline
        if settings.is_llm_configured and combined_text and not baseline.urgent_keywords_found and not baseline.do_not_call_requested:
            try:
                from langchain_core.messages import HumanMessage, SystemMessage
                from langchain_openai import ChatOpenAI

                llm = ChatOpenAI(
                    api_key=settings.OPENAI_API_KEY,
                    base_url=settings.OPENAI_BASE_URL,
                    model=settings.OPENAI_MODEL,
                    temperature=0,
                ).with_structured_output(ExtractedRepairDetails)

                sys_prompt = (
                    "You are a multilingual Hindi/English repair intake extractor for Shramii Home Appliance Repair. "
                    "Extract structured repair information strictly from the customer's words. "
                    "NEVER invent missing landmarks, addresses, or time slots. "
                    "If time is vague (e.g., 'after lunch', 'maybe', 'dopahar ke baad'), set preferred_time_slot=null and vague_time_detected=true. "
                    "Detect urgent hazards (burning smell, smoke, sparks, shock, gas leakage) and set urgency='urgent', requires_human=true."
                )
                llm_out = llm.invoke(
                    [
                        SystemMessage(content=sys_prompt),
                        HumanMessage(content=f"Selected keypad: {selected_key}\nCustomer text: {combined_text}"),
                    ]
                )
                if isinstance(llm_out, ExtractedRepairDetails):
                    llm_out.extraction_mode = "llm"
                    # Preserve deterministic safety/contradiction guards
                    if baseline.contradiction_detected:
                        llm_out.contradiction_detected = True
                        llm_out.requires_human = True
                    if baseline.vague_time_detected and llm_out.preferred_time_slot is None:
                        llm_out.vague_time_detected = True
                    extracted = llm_out
            except Exception:
                extracted = baseline

        # Build follow-up prompt if fields are missing and not urgent/contradiction/DNC
        follow_up_question = None
        if extracted.urgency == "urgent":
            follow_up_question = (
                "URGENT SAFETY NOTICE: Please stop using the appliance immediately and disconnect the power supply "
                "(or gas valve) ONLY if it is safe to do so. I am escalating your case to a human safety operator right now."
            )
        elif extracted.contradiction_detected:
            follow_up_question = (
                "You pressed 1 to confirm, but mentioned you will not be home. "
                "I have NOT confirmed the visit and updated its status to NEEDS_RESCHEDULE so we can pick a better day/time."
            )
        elif extracted.vague_time_detected:
            follow_up_question = (
                f"You mentioned '{extracted.vague_time_phrase or 'a flexible time'}', which is too broad to assign a technician. "
                "Could you please choose a specific 2-hour slot (10:00-12:00, 12:00-14:00, 14:00-16:00, or 16:00-18:00), "
                "or I can connect you with a human coordinator?"
            )
        elif extracted.missing_fields and combined_text:
            readable = ", ".join(f.replace("_", " ") for f in extracted.missing_fields)
            follow_up_question = (
                f"Thank you. To finalize your booking, could you please provide your {readable}?"
                if extracted.language == "en"
                else f"Dhanyavaad. Booking poori karne ke liye kripya apna {readable} batayein?"
            )

        return {
            "extracted": extracted.model_dump(),
            "follow_up_question": follow_up_question,
            "trace": trace,
        }
