"""Database repository helpers and SQL reporting queries."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.models import (
    CallResponse,
    Customer,
    DoNotCall,
    HumanHandoff,
    Technician,
    TechnicianSchedule,
    Visit,
    WaitingList,
)

TOMORROW_SCHEDULE_SQL = """
SELECT
    t.id AS technician_id,
    t.name AS technician_name,
    t.max_daily_workload,
    ts.schedule_date,
    ts.slot_start,
    ts.slot_end,
    ts.status AS schedule_status,
    v.id AS visit_id,
    v.appliance_type,
    v.problem_description,
    v.status AS visit_status,
    v.urgency,
    c.id AS customer_id,
    c.name AS customer_name,
    c.landmark AS customer_landmark
FROM technicians t
LEFT JOIN technician_schedules ts
    ON t.id = ts.technician_id
    AND ts.schedule_date = :target_date
    AND ts.status = 'BOOKED'
LEFT JOIN visits v
    ON ts.visit_id = v.id
LEFT JOIN customers c
    ON v.customer_id = c.id
ORDER BY t.id ASC, ts.slot_start ASC;
""".strip()


def get_tomorrow_date() -> date:
    return date.today() + timedelta(days=1)


def is_customer_dnc(db: Session, customer_id: str) -> bool:
    return db.query(DoNotCall).filter(DoNotCall.customer_id == customer_id).first() is not None


def get_tomorrow_schedule_grouped_by_technician(db: Session, target_date: date | None = None) -> Dict[str, Any]:
    """Execute the relational SQL query listing tomorrow's schedule grouped by technician."""
    target = target_date or get_tomorrow_date()
    rows = db.execute(text(TOMORROW_SCHEDULE_SQL), {"target_date": str(target)}).mappings().all()

    technicians_all = db.query(Technician).order_by(Technician.id).all()
    grouped: Dict[str, Dict[str, Any]] = {}
    for tech in technicians_all:
        grouped[tech.id] = {
            "technician_id": tech.id,
            "name": tech.name,
            "phone": tech.phone,
            "skills": tech.skills,
            "available_slots": tech.available_slots,
            "service_areas": tech.service_areas,
            "max_daily_workload": tech.max_daily_workload,
            "assigned_appointments": [],
            "booked_slots": [],
            "free_slots": [],
            "cancelled_slots": [],
        }

    for row in rows:
        tid = row["technician_id"]
        if tid not in grouped:
            continue
        if row["visit_id"] is not None:
            slot_label = f"{row['slot_start']}-{row['slot_end']}"
            grouped[tid]["assigned_appointments"].append(
                {
                    "visit_id": row["visit_id"],
                    "customer_id": row["customer_id"],
                    "customer_name": row["customer_name"],
                    "customer_landmark": row["customer_landmark"],
                    "appliance_type": row["appliance_type"],
                    "problem_description": row["problem_description"],
                    "slot": slot_label,
                    "slot_start": row["slot_start"],
                    "slot_end": row["slot_end"],
                    "visit_status": row["visit_status"],
                    "urgency": row["urgency"],
                }
            )
            grouped[tid]["booked_slots"].append(slot_label)

    # Include released/cancelled schedule slots for visibility on the board
    released_rows = (
        db.query(TechnicianSchedule, Visit, Customer)
        .join(Visit, TechnicianSchedule.visit_id == Visit.id)
        .join(Customer, Visit.customer_id == Customer.id)
        .filter(
            TechnicianSchedule.schedule_date == target,
            TechnicianSchedule.status.in_(["RELEASED", "CANCELLED"]),
        )
        .all()
    )
    for sched, visit, cust in released_rows:
        if sched.technician_id in grouped:
            grouped[sched.technician_id]["cancelled_slots"].append(
                {
                    "visit_id": visit.id,
                    "customer_id": cust.id,
                    "customer_name": cust.name,
                    "slot": f"{sched.slot_start}-{sched.slot_end}",
                    "appliance_type": visit.appliance_type,
                    "status": sched.status,
                }
            )

    for tech_data in grouped.values():
        booked_set = set(tech_data["booked_slots"])
        free_list = []
        for s in tech_data["available_slots"]:
            label = f"{s['start']}-{s['end']}" if isinstance(s, dict) else str(s)
            if label not in booked_set:
                free_list.append(label)
        tech_data["free_slots"] = free_list
        tech_data["current_workload"] = len(tech_data["assigned_appointments"])

    return {
        "schedule_date": str(target),
        "sql_query": TOMORROW_SCHEDULE_SQL,
        "technicians": list(grouped.values()),
    }


def get_dashboard_metrics(db: Session) -> Dict[str, Any]:
    """Compute real operational KPIs and chart distributions directly from DB state."""
    tomorrow = get_tomorrow_date()
    visits = db.query(Visit).filter(Visit.visit_date == tomorrow).all()
    technicians = db.query(Technician).all()
    waiting = db.query(WaitingList).all()
    calls = db.query(CallResponse).all()
    handoffs = db.query(HumanHandoff).all()
    dnc = db.query(DoNotCall).all()

    status_counts: Dict[str, int] = {}
    for v in visits:
        status_counts[v.status] = status_counts.get(v.status, 0) + 1

    outcome_counts: Dict[str, int] = {}
    for c in calls:
        outcome_counts[c.call_outcome] = outcome_counts.get(c.call_outcome, 0) + 1

    schedule = get_tomorrow_schedule_grouped_by_technician(db, tomorrow)
    tech_workload = [
        {
            "technician_id": t["technician_id"],
            "name": t["name"],
            "assigned": t["current_workload"],
            "capacity": t["max_daily_workload"],
            "available": max(0, len(t["free_slots"])),
        }
        for t in schedule["technicians"]
    ]

    return {
        "kpis": {
            "total_appointments": len(visits),
            "total_technicians": len(technicians),
            "waiting_list_customers": sum(1 for w in waiting if w.status == "WAITING"),
            "waiting_list_total": len(waiting),
            "waiting_list_allocated": sum(1 for w in waiting if w.status == "ALLOCATED"),
            "calls_completed": len(calls),
            "confirmed_appointments": status_counts.get("CONFIRMED", 0),
            "cancelled_appointments": status_counts.get("CANCELLED", 0),
            "rescheduled_appointments": status_counts.get("RESCHEDULED", 0) + status_counts.get("NEEDS_RESCHEDULE", 0),
            "unanswered_calls": outcome_counts.get("NO_ANSWER", 0),
            "human_handoffs": sum(1 for h in handoffs if h.status == "OPEN"),
            "human_handoffs_total": len(handoffs),
            "urgent_cases": sum(1 for v in visits if v.urgency == "urgent" or v.status == "URGENT_ESCALATED"),
            "do_not_call_count": len(dnc),
        },
        "call_outcome_distribution": [
            {"outcome": k, "count": v} for k, v in sorted(outcome_counts.items())
        ] or [{"outcome": "PENDING_CALLS", "count": len(visits)}],
        "appointment_status_distribution": [
            {"status": k, "count": v} for k, v in sorted(status_counts.items())
        ],
        "technician_workload": tech_workload,
    }
