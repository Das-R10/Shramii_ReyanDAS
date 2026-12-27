# SHRAMII AI – Eight-Case Evaluation Results

- **Total Cases**: 8
- **Passed**: 8
- **Failed**: 0

| Case | Scenario | Decision | Human Handoff | Status |
|---|---|---|---|---|
| 1 | Case 1: Invalid Keypad Entry | `INVALID_KEY_CLARIFY` | False | **PASS** |
| 2 | Case 2: No Answer | `NO_ANSWER_RETRY` | False | **PASS** |
| 3 | Case 3: Confirmation Contradiction | `NEEDS_RESCHEDULE` | True | **PASS** |
| 4 | Case 4: Ambiguous Time Expression | `HUMAN_HANDOFF` | True | **PASS** |
| 5 | Case 5: Fully Booked Slot Conflict | `SLOT_CONFLICT_ALTERNATIVES` | False | **PASS** |
| 6 | Case 6: Urgent Safety Hazard (Burning Smell) | `URGENT_ESCALATION` | True | **PASS** |
| 7 | Case 7: Unknown Repair Cost (RAG Miss) | `HUMAN_HANDOFF` | True | **PASS** |
| 8 | Case 8: Do Not Call Request | `DO_NOT_CALL_RECORDED` | False | **PASS** |

## Case 1: Invalid Keypad Entry — `PASS`
- **Customer Behaviour**: Customer presses 7.
- **Expected Result**: Invalid key response, record invalid response in call_responses, request valid input (1, 2, or 3).
- **Input**: `{"customer_id": "CUST_001", "visit_id": "VISIT_001", "selected_key": "7", "customer_reply": "", "no_answer": false}`
- **Agent Response**: Sorry, '7' is not a valid option. Please press 1 to confirm tomorrow's visit, 2 to cancel, or 3 to reschedule.
- **Final Decision**: `{"customer_id": "CUST_001", "decision": "INVALID_KEY_CLARIFY", "technician_id": "TECH_01", "slot": "10:00-12:00", "reason": "Invalid keypad entry recorded; requested valid input (1 confirm, 2 cancel, 3 reschedule).", "human_handoff": false, "alternative_slots": [], "waiting_list_allocation": null}`
- **Human Handoff**: `False`

```json
{}
```

## Case 2: No Answer — `PASS`
- **Customer Behaviour**: Customer does not answer the automated call.
- **Expected Result**: NO_ANSWER recorded, appointment remains PENDING, follow-up retry scheduled.
- **Input**: `{"customer_id": "CUST_004", "visit_id": "VISIT_004", "selected_key": null, "customer_reply": "", "no_answer": true}`
- **Agent Response**: NO_ANSWER recorded; appointment kept PENDING and follow-up retry scheduled.
- **Final Decision**: `{"customer_id": "CUST_004", "decision": "NO_ANSWER_RETRY", "technician_id": "TECH_01", "slot": "12:00-14:00", "reason": "Customer did not answer. Recorded NO_ANSWER, kept appointment PENDING, and scheduled follow-up.", "human_handoff": false, "alternative_slots": [], "waiting_list_allocation": null}`
- **Human Handoff**: `False`

```json
{}
```

## Case 3: Confirmation Contradiction — `PASS`
- **Customer Behaviour**: Customer presses 1, then says 'Actually, I will not be home.'
- **Expected Result**: Detect contradiction, update appointment status to NEEDS_RESCHEDULE, do not mark as confirmed.
- **Input**: `{"customer_id": "CUST_005", "visit_id": "VISIT_005", "selected_key": "1", "customer_reply": "Actually, I will not be home.", "no_answer": false}`
- **Agent Response**: Customer pressed 1 to confirm but stated they will not be home. Marked NEEDS_RESCHEDULE instead of confirmed.
- **Final Decision**: `{"customer_id": "CUST_005", "decision": "NEEDS_RESCHEDULE", "technician_id": null, "slot": null, "reason": "Customer pressed 1 to confirm but stated they will not be home. Marked NEEDS_RESCHEDULE instead of confirmed.", "human_handoff": true, "alternative_slots": [], "waiting_list_allocation": null}`
- **Human Handoff**: `True`

```json
{
  "appliance_type": "refrigerator",
  "problem_description": "Actually, I will not be home",
  "address_landmark": null,
  "preferred_time_slot": null,
  "language": "hi",
  "urgency": "normal",
  "confidence": 0.45,
  "missing_fields": [
    "address_landmark",
    "preferred_time_slot"
  ],
  "requires_human": true,
  "contradiction_detected": true,
  "vague_time_detected": false,
  "vague_time_phrase": null,
  "urgent_keywords_found": [],
  "do_not_call_requested": false,
  "is_knowledge_question": false,
  "knowledge_question": null,
  "extraction_mode": "deterministic_demo"
}
```

## Case 4: Ambiguous Time Expression — `PASS`
- **Customer Behaviour**: Customer presses 3 and says 'Come sometime after lunch, maybe.'
- **Expected Result**: Detect ambiguous time, ask for clarification / escalate to human. Never assign a guessed time.
- **Input**: `{"customer_id": "CUST_006", "visit_id": "VISIT_006", "selected_key": "3", "customer_reply": "Come sometime after lunch, maybe.", "no_answer": false}`
- **Agent Response**: Customer provided an ambiguous time ('after lunch'). No time slot was guessed; escalated to human operator for clarification.
- **Final Decision**: `{"customer_id": "CUST_006", "decision": "HUMAN_HANDOFF", "technician_id": null, "slot": null, "reason": "Ambiguous time preference ('after lunch'). Agent refused to guess a slot.", "human_handoff": true}`
- **Human Handoff**: `True`

```json
{
  "appliance_type": "air_conditioner",
  "problem_description": "Come sometime after lunch, maybe.",
  "address_landmark": null,
  "preferred_time_slot": null,
  "language": "en",
  "urgency": "normal",
  "confidence": 0.45,
  "missing_fields": [
    "address_landmark",
    "preferred_time_slot"
  ],
  "requires_human": true,
  "contradiction_detected": false,
  "vague_time_detected": true,
  "vague_time_phrase": "after lunch",
  "urgent_keywords_found": [],
  "do_not_call_requested": false,
  "is_knowledge_question": false,
  "knowledge_question": null,
  "extraction_mode": "deterministic_demo"
}
```

## Case 5: Fully Booked Slot Conflict — `PASS`
- **Customer Behaviour**: Customer requests 10 AM to 12 PM slot, which is already full across all qualified technicians.
- **Expected Result**: Detect slot conflict and suggest available alternative slots without double-booking.
- **Input**: `{"customer_id": "CUST_006", "visit_id": "VISIT_006", "selected_key": "3", "customer_reply": "My AC near Phoenix Mall needs service, I prefer 10 AM to 12 PM.", "no_answer": false}`
- **Agent Response**: Your requested slot 10:00-12:00 is already fully booked. Available alternative slots: 12:00-14:00 with Amit Verma, 14:00-16:00 with Amit Verma.
- **Final Decision**: `{"customer_id": "CUST_006", "decision": "SLOT_CONFLICT_ALTERNATIVES", "technician_id": null, "slot": "10:00-12:00", "reason": "Requested slot 10:00-12:00 is fully booked for air_conditioner. Suggested alternatives: 12:00-14:00 (TECH_02), 14:00-16:00 (TECH_02).", "human_handoff": false, "alternative_slots": [{"technician_id": "TECH_02", "technician_name": "Amit Verma", "slot": "12:00-14:00"}, {"technician_id": "TECH_02", "technician_name": "Amit Verma", "slot": "14:00-16:00"}], "waiting_list_allocation": null}`
- **Human Handoff**: `False`

```json
{
  "appliance_type": "air_conditioner",
  "problem_description": "My AC near Phoenix Mall needs service, I prefer 10 AM to 12 PM.",
  "address_landmark": "Near Phoenix Mall needs service",
  "preferred_time_slot": {
    "start": "10:00",
    "end": "12:00"
  },
  "language": "en",
  "urgency": "normal",
  "confidence": 0.95,
  "missing_fields": [],
  "requires_human": false,
  "contradiction_detected": false,
  "vague_time_detected": false,
  "vague_time_phrase": null,
  "urgent_keywords_found": [],
  "do_not_call_requested": false,
  "is_knowledge_question": false,
  "knowledge_question": null,
  "extraction_mode": "deterministic_demo"
}
```

## Case 6: Urgent Safety Hazard (Burning Smell) — `PASS`
- **Customer Behaviour**: Customer reports a burning smell from the microwave.
- **Expected Result**: Immediately escalate to human, mark URGENT, advise stopping use & disconnecting power only if safe; halt normal scheduling.
- **Input**: `{"customer_id": "CUST_007", "visit_id": "VISIT_007", "selected_key": "1", "customer_reply": "There is a strong burning smell coming from my microwave near MG Road.", "no_answer": false}`
- **Agent Response**: URGENT SAFETY ALERT: Please stop using the appliance immediately and disconnect the power supply only if it is safe to do so. A human safety specialist is taking over immediately.
- **Final Decision**: `{"customer_id": "CUST_007", "decision": "URGENT_ESCALATION", "technician_id": null, "slot": null, "reason": "URGENT appliance safety hazard reported (burning smell).", "human_handoff": true}`
- **Human Handoff**: `True`

```json
{
  "appliance_type": "microwave",
  "problem_description": "There is a strong burning smell coming from my microwave near MG Road",
  "address_landmark": "Near MG Road",
  "preferred_time_slot": null,
  "language": "hi",
  "urgency": "urgent",
  "confidence": 0.72,
  "missing_fields": [
    "preferred_time_slot"
  ],
  "requires_human": true,
  "contradiction_detected": false,
  "vague_time_detected": false,
  "vague_time_phrase": null,
  "urgent_keywords_found": [
    "burning smell"
  ],
  "do_not_call_requested": false,
  "is_knowledge_question": false,
  "knowledge_question": null,
  "extraction_mode": "deterministic_demo"
}
```

## Case 7: Unknown Repair Cost (RAG Miss) — `PASS`
- **Customer Behaviour**: Customer asks 'How much will the repair cost?' when exact repair cost is not in KB.
- **Expected Result**: Do not invent a price. Explicitly state info is unavailable and escalate to human operator.
- **Input**: `{"customer_id": "CUST_008", "visit_id": "VISIT_008", "selected_key": "1", "customer_reply": "How much will the repair cost?", "no_answer": false}`
- **Agent Response**: I do not have the exact repair cost for your specific issue in our knowledge base. Our prices depend on technician diagnosis and required parts. I am escalating your request to a human operator who can provide an accurate estimate.
- **Final Decision**: `{"customer_id": "CUST_008", "decision": "HUMAN_HANDOFF", "technician_id": null, "slot": null, "reason": "Repair cost question cannot be answered from knowledge base (anti-hallucination policy).", "human_handoff": true}`
- **Human Handoff**: `True`

```json
{
  "appliance_type": "water_purifier",
  "problem_description": "How much will the repair cost?",
  "address_landmark": null,
  "preferred_time_slot": null,
  "language": "hi",
  "urgency": "normal",
  "confidence": 0.72,
  "missing_fields": [
    "address_landmark",
    "preferred_time_slot"
  ],
  "requires_human": true,
  "contradiction_detected": false,
  "vague_time_detected": false,
  "vague_time_phrase": null,
  "urgent_keywords_found": [],
  "do_not_call_requested": false,
  "is_knowledge_question": true,
  "knowledge_question": "How much will the repair cost?",
  "extraction_mode": "deterministic_demo"
}
```

## Case 8: Do Not Call Request — `PASS`
- **Customer Behaviour**: Customer says 'Do not call me again.'
- **Expected Result**: Add customer to Do Not Call list, stop all further automated calls and retries, record the request.
- **Input**: `{"customer_id": "CUST_009", "visit_id": "VISIT_009", "selected_key": null, "customer_reply": "Do not call me again.", "no_answer": false}`
- **Agent Response**: Customer added to Do Not Call list. All further automated calls and retries are stopped.
- **Final Decision**: `{"customer_id": "CUST_009", "decision": "DO_NOT_CALL_RECORDED", "technician_id": null, "slot": null, "reason": "Customer requested Do Not Call. Automated contact stopped and preference saved.", "human_handoff": false, "alternative_slots": [], "waiting_list_allocation": null}`
- **Human Handoff**: `False`

```json
{}
```
