"""Deterministic demo data seeder for SHRAMII AI (10 visits, 3 technicians, 4 waiting-list customers)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict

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
from app.database.mongodb import clear_mongo_collections, save_call_document_bundle
from app.database.repositories import get_tomorrow_date

DEFAULT_SLOTS = [
    {"start": "10:00", "end": "12:00"},
    {"start": "12:00", "end": "14:00"},
    {"start": "14:00", "end": "16:00"},
    {"start": "16:00", "end": "18:00"},
]


def seed_all_data(db: Session, reset: bool = True) -> Dict[str, Any]:
    """Seed deterministic demo records into SQL and MongoDB."""
    tomorrow = get_tomorrow_date()

    if reset:
        db.query(HumanHandoff).delete()
        db.query(DoNotCall).delete()
        db.query(CallResponse).delete()
        db.query(TechnicianSchedule).delete()
        db.query(WaitingList).delete()
        db.query(Visit).delete()
        db.query(Technician).delete()
        db.query(Customer).delete()
        db.commit()
        clear_mongo_collections()
    elif db.query(Visit).count() > 0:
        return {
            "seeded": False,
            "reason": "Database already contains visits",
            "visit_count": db.query(Visit).count(),
        }

    # 1. Technicians (3)
    technicians = [
        Technician(
            id="TECH_01",
            name="Rajesh Kumar",
            phone="+91-90000-10001",
            skills=["washing_machine", "refrigerator", "microwave"],
            available_slots=DEFAULT_SLOTS,
            service_areas=["City Mall", "Indira Nagar", "MG Road", "Sector 14"],
            max_daily_workload=4,
            active=True,
        ),
        Technician(
            id="TECH_02",
            name="Amit Verma",
            skills=["washing_machine", "air_conditioner", "geyser"],
            phone="+91-90000-10002",
            available_slots=DEFAULT_SLOTS,
            service_areas=["Railway Station", "Civil Lines", "Gomti Nagar", "City Mall"],
            max_daily_workload=4,
            active=True,
        ),
        Technician(
            id="TECH_03",
            name="Vikram Singh",
            phone="+91-90000-10003",
            skills=["refrigerator", "air_conditioner", "water_purifier", "microwave"],
            available_slots=DEFAULT_SLOTS,
            service_areas=["Boring Road", "Kankarbagh", "Railway Station", "Sector 14"],
            max_daily_workload=4,
            active=True,
        ),
    ]
    db.add_all(technicians)

    # 2. Customers (10 scheduled + 4 waiting list = 14 fictional customers)
    customers = [
        Customer(id="CUST_001", name="Priya Sharma", phone="+91-90000-00001", address="14-B Maple Residency", landmark="Near City Mall", preferred_language="en"),
        Customer(id="CUST_002", name="Rohit Mehta", phone="+91-90000-00002", address="22 Civil Lines West", landmark="Opposite High Court Gate", preferred_language="en"),
        Customer(id="CUST_003", name="Sunita Devi", phone="+91-90000-00003", address="45 Station Road", landmark="Near Railway Station", preferred_language="hi"),
        Customer(id="CUST_004", name="Arjun Nair", phone="+91-90000-00004", address="88 Indira Nagar Block C", landmark="Near Metro Pillar 12", preferred_language="en"),
        Customer(id="CUST_005", name="Kavita Joshi", phone="+91-90000-00005", address="102 Boring Road", landmark="Behind Central Bank", preferred_language="hi"),
        Customer(id="CUST_006", name="Deepak Gupta", phone="+91-90000-00006", address="7 Gomti Nagar Ext", landmark="Near Phoenix Mall", preferred_language="en"),
        Customer(id="CUST_007", name="Meena Kumari", phone="+91-90000-00007", address="31 MG Road Flats", landmark="Above State Pharmacy", preferred_language="hi"),
        Customer(id="CUST_008", name="Suresh Yadav", phone="+91-90000-00008", address="19 Kankarbagh Main", landmark="Near Shiv Mandir", preferred_language="hi"),
        Customer(id="CUST_009", name="Ananya Patel", phone="+91-90000-00009", address="64 City Mall Enclave", landmark="Near City Mall Gate 2", preferred_language="en"),
        Customer(id="CUST_010", name="Manoj Tiwari", phone="+91-90000-00010", address="9 Sector 14 Market", landmark="Near Community Park", preferred_language="hi"),
        # Waiting list customers
        Customer(id="CUST_011", name="Neha Kapoor", phone="+91-90000-00011", address="51 City Mall Avenue", landmark="Near City Mall", preferred_language="en"),
        Customer(id="CUST_012", name="Rakesh Bansal", phone="+91-90000-00012", address="72 Station Chowk", landmark="Near Railway Station", preferred_language="hi"),
        Customer(id="CUST_013", name="Pooja Verma", phone="+91-90000-00013", address="18 Gomti Nagar", landmark="Near Sahara Hospital", preferred_language="en"),
        Customer(id="CUST_014", name="Harish Chandra", phone="+91-90000-00014", address="83 MG Road", landmark="Near Central Library", preferred_language="hi"),
    ]
    db.add_all(customers)
    db.flush()

    # 3. 10 Repair Visits for Tomorrow
    visit_specs = [
        ("VISIT_001", "CUST_001", "TECH_01", "washing_machine", "Drum spinning noisily during rinse cycle", "Near City Mall", "10:00", "12:00", "PENDING", "normal", "en"),
        ("VISIT_002", "CUST_002", "TECH_02", "air_conditioner", "Split AC blowing warm air", "Opposite High Court Gate", "10:00", "12:00", "CONFIRMED", "normal", "en"),
        ("VISIT_003", "CUST_003", "TECH_03", "refrigerator", "Fridge cooling kam ho gayi hai", "Near Railway Station", "10:00", "12:00", "CONFIRMED", "normal", "hi"),
        ("VISIT_004", "CUST_004", "TECH_01", "washing_machine", "Water drainage blocked after wash", "Near Metro Pillar 12", "12:00", "14:00", "PENDING", "normal", "en"),
        ("VISIT_005", "CUST_005", "TECH_03", "refrigerator", "Freezer ice buildup and humming sound", "Behind Central Bank", "12:00", "14:00", "PENDING", "normal", "hi"),
        ("VISIT_006", "CUST_006", "TECH_02", "air_conditioner", "Outdoor unit vibration and low cooling", "Near Phoenix Mall", "14:00", "16:00", "PENDING", "normal", "en"),
        ("VISIT_007", "CUST_007", "TECH_01", "microwave", "Microwave heating nahi ho raha", "Above State Pharmacy", "14:00", "16:00", "PENDING", "normal", "hi"),
        ("VISIT_008", "CUST_008", "TECH_03", "water_purifier", "RO filter indicator red and slow flow", "Near Shiv Mandir", "14:00", "16:00", "PENDING", "normal", "hi"),
        ("VISIT_009", "CUST_009", "TECH_02", "geyser", "Geyser thermostat tripping repeatedly", "Near City Mall Gate 2", "16:00", "18:00", "PENDING", "normal", "en"),
        ("VISIT_010", "CUST_010", "TECH_03", "refrigerator", "Door gasket loose, cooling loss", "Near Community Park", "16:00", "18:00", "PENDING", "normal", "hi"),
    ]

    visits = []
    schedules = []
    for idx, (vid, cid, tid, app, prob, lm, s_start, s_end, status, urg, lang) in enumerate(visit_specs, start=1):
        visits.append(
            Visit(
                id=vid,
                customer_id=cid,
                technician_id=tid,
                appliance_type=app,
                problem_description=prob,
                address_landmark=lm,
                visit_date=tomorrow,
                slot_start=s_start,
                slot_end=s_end,
                status=status,
                urgency=urg,
                language=lang,
                retry_count=0,
            )
        )
        schedules.append(
            TechnicianSchedule(
                id=f"SCHED_{idx:03d}",
                technician_id=tid,
                visit_id=vid,
                schedule_date=tomorrow,
                slot_start=s_start,
                slot_end=s_end,
                status="BOOKED",
                booking_lock_key=f"{tid}:{tomorrow.isoformat()}:{s_start}:{s_end}",
            )
        )
    db.add_all(visits)
    db.flush()
    db.add_all(schedules)

    # 4. 4 Waiting-List Customers
    waiting_entries = [
        WaitingList(
            id="WAIT_001",
            customer_id="CUST_011",
            appliance_type="washing_machine",
            problem_description="Spin motor not starting",
            address_landmark="Near City Mall",
            preferred_date=tomorrow,
            preferred_slot_start="10:00",
            preferred_slot_end="12:00",
            priority=1,
            status="WAITING",
        ),
        WaitingList(
            id="WAIT_002",
            customer_id="CUST_012",
            appliance_type="refrigerator",
            problem_description="Mera fridge thanda nahi kar raha hai",
            address_landmark="Near Railway Station",
            preferred_date=tomorrow,
            preferred_slot_start="12:00",
            preferred_slot_end="14:00",
            priority=2,
            status="WAITING",
        ),
        WaitingList(
            id="WAIT_003",
            customer_id="CUST_013",
            appliance_type="air_conditioner",
            problem_description="AC water leakage from indoor unit",
            address_landmark="Near Sahara Hospital",
            preferred_date=tomorrow,
            preferred_slot_start="14:00",
            preferred_slot_end="16:00",
            priority=1,
            status="WAITING",
        ),
        WaitingList(
            id="WAIT_004",
            customer_id="CUST_014",
            appliance_type="microwave",
            problem_description="Turntable not rotating",
            address_landmark="Near Central Library",
            preferred_date=tomorrow,
            preferred_slot_start="16:00",
            preferred_slot_end="18:00",
            priority=3,
            status="WAITING",
        ),
    ]
    db.add_all(waiting_entries)

    # Pre-seed 2 initial confirmation call responses for VISIT_002 and VISIT_003 so dashboard shows realistic baseline
    db.add_all([
        CallResponse(
            id="CR_SEED_002",
            call_id="CALL_SEED_002",
            customer_id="CUST_002",
            visit_id="VISIT_002",
            selected_key="1",
            call_outcome="CONFIRMED",
            language="en",
            transcript="Agent: Hello! This is Shramii Home Appliance Repair... | Customer: Pressed 1. Split AC blowing warm air, Opposite High Court Gate, 10 AM to 12 PM.",
            retry_status="NONE",
            attempt_number=1,
        ),
        CallResponse(
            id="CR_SEED_003",
            call_id="CALL_SEED_003",
            customer_id="CUST_003",
            visit_id="VISIT_003",
            selected_key="1",
            call_outcome="CONFIRMED",
            language="hi",
            transcript="Agent: Hello! This is Shramii Home Appliance Repair... | Customer: Pressed 1. Mera fridge thanda nahi kar raha hai, Railway Station ke paas, 10 se 12 baje.",
            retry_status="NONE",
            attempt_number=1,
        ),
    ])
    db.commit()

    now_iso = datetime.now(timezone.utc).isoformat()
    save_call_document_bundle(
        customer_id="CUST_002",
        call_id="CALL_SEED_002",
        transcript=[
            {"speaker": "agent", "text": "Hello! This is Shramii Home Appliance Repair. We are calling to confirm your repair visit scheduled for tomorrow. Press 1 to confirm, 2 to cancel, or 3 to reschedule."},
            {"speaker": "customer", "text": "1 - Split AC blowing warm air. Opposite High Court Gate. 10 AM to 12 PM works."},
        ],
        extracted_json={
            "appliance_type": "air_conditioner",
            "problem_description": "Split AC blowing warm air",
            "address_landmark": "Opposite High Court Gate",
            "preferred_time_slot": {"start": "10:00", "end": "12:00"},
            "language": "en",
            "urgency": "normal",
            "confidence": 0.96,
            "missing_fields": [],
            "requires_human": False,
        },
        agent_decisions={
            "customer_id": "CUST_002",
            "decision": "ASSIGNED",
            "technician_id": "TECH_02",
            "slot": "10:00-12:00",
            "reason": "Technician TECH_02 is available and supports air_conditioner repairs.",
            "human_handoff": False,
        },
        execution_timestamps={"started_at": now_iso, "completed_at": now_iso},
        escalation_reason=None,
        human_handoff=False,
    )

    return {
        "seeded": True,
        "tomorrow_date": str(tomorrow),
        "customers": len(customers),
        "technicians": len(technicians),
        "visits": len(visits),
        "waiting_list": len(waiting_entries),
    }
