"""SQLAlchemy 2.0 PostgreSQL models with constraints, indexes, and double-booking protection."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    address: Mapped[str] = mapped_column(String(255), nullable=False)
    landmark: Mapped[str] = mapped_column(String(180), nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(10), nullable=False, default="en")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    visits: Mapped[List["Visit"]] = relationship("Visit", back_populates="customer", cascade="all, delete-orphan")
    call_responses: Mapped[List["CallResponse"]] = relationship("CallResponse", back_populates="customer")
    do_not_call_entry: Mapped[Optional["DoNotCall"]] = relationship("DoNotCall", back_populates="customer", uselist=False)


class Technician(Base):
    __tablename__ = "technicians"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    skills: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    available_slots: Mapped[List[Dict[str, str]]] = mapped_column(JSON, nullable=False, default=list)
    service_areas: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    max_daily_workload: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    visits: Mapped[List["Visit"]] = relationship("Visit", back_populates="technician")
    schedules: Mapped[List["TechnicianSchedule"]] = relationship("TechnicianSchedule", back_populates="technician")

    __table_args__ = (
        CheckConstraint("max_daily_workload > 0", name="ck_technician_positive_workload"),
    )


class Visit(Base):
    __tablename__ = "visits"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(32), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    technician_id: Mapped[Optional[str]] = mapped_column(String(32), ForeignKey("technicians.id", ondelete="SET NULL"), nullable=True, index=True)
    appliance_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    problem_description: Mapped[str] = mapped_column(Text, nullable=False)
    address_landmark: Mapped[str] = mapped_column(String(255), nullable=False)
    visit_date: Mapped[datetime] = mapped_column(Date, nullable=False, index=True)
    slot_start: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    slot_end: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING", index=True)
    urgency: Mapped[str] = mapped_column(String(16), nullable=False, default="normal", index=True)
    language: Mapped[str] = mapped_column(String(10), nullable=False, default="en")
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    customer: Mapped["Customer"] = relationship("Customer", back_populates="visits")
    technician: Mapped[Optional["Technician"]] = relationship("Technician", back_populates="visits")
    schedules: Mapped[List["TechnicianSchedule"]] = relationship("TechnicianSchedule", back_populates="visit")

    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING','CONFIRMED','CANCELLED','RESCHEDULED','NEEDS_RESCHEDULE','URGENT_ESCALATED','HUMAN_HANDOFF','COMPLETED','DO_NOT_CALL')",
            name="ck_visits_status",
        ),
        CheckConstraint("urgency IN ('normal','urgent')", name="ck_visits_urgency"),
        Index("ix_visits_date_status", "visit_date", "status"),
    )


class WaitingList(Base):
    __tablename__ = "waiting_list"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(32), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    appliance_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    problem_description: Mapped[str] = mapped_column(Text, nullable=False)
    address_landmark: Mapped[str] = mapped_column(String(255), nullable=False)
    preferred_date: Mapped[datetime] = mapped_column(Date, nullable=False, index=True)
    preferred_slot_start: Mapped[str] = mapped_column(String(10), nullable=False)
    preferred_slot_end: Mapped[str] = mapped_column(String(10), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="WAITING", index=True)
    allocated_visit_id: Mapped[Optional[str]] = mapped_column(String(32), ForeignKey("visits.id", ondelete="SET NULL"), nullable=True)
    allocated_technician_id: Mapped[Optional[str]] = mapped_column(String(32), ForeignKey("technicians.id", ondelete="SET NULL"), nullable=True)
    allocation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    customer: Mapped["Customer"] = relationship("Customer")

    __table_args__ = (
        CheckConstraint("status IN ('WAITING','ALLOCATED','CANCELLED')", name="ck_waiting_list_status"),
        CheckConstraint("priority >= 1", name="ck_waiting_list_priority"),
    )


class CallResponse(Base):
    __tablename__ = "call_responses"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    call_id: Mapped[str] = mapped_column(String(40), nullable=False, unique=True, index=True)
    customer_id: Mapped[str] = mapped_column(String(32), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    visit_id: Mapped[Optional[str]] = mapped_column(String(32), ForeignKey("visits.id", ondelete="SET NULL"), nullable=True, index=True)
    selected_key: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    call_outcome: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(10), nullable=False, default="en")
    transcript: Mapped[str] = mapped_column(Text, nullable=False)
    retry_status: Mapped[str] = mapped_column(String(32), nullable=False, default="NONE")
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    customer: Mapped["Customer"] = relationship("Customer", back_populates="call_responses")


class TechnicianSchedule(Base):
    __tablename__ = "technician_schedules"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    technician_id: Mapped[str] = mapped_column(String(32), ForeignKey("technicians.id", ondelete="CASCADE"), nullable=False, index=True)
    visit_id: Mapped[str] = mapped_column(String(32), ForeignKey("visits.id", ondelete="CASCADE"), nullable=False, index=True)
    schedule_date: Mapped[datetime] = mapped_column(Date, nullable=False, index=True)
    slot_start: Mapped[str] = mapped_column(String(10), nullable=False)
    slot_end: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="BOOKED", index=True)
    # Set to "{technician_id}:{schedule_date}:{slot_start}:{slot_end}" while BOOKED; NULL when RELEASED.
    # Guarantees at most one active booking per technician+date+slot across both PostgreSQL and SQLite.
    booking_lock_key: Mapped[Optional[str]] = mapped_column(String(96), nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    technician: Mapped["Technician"] = relationship("Technician", back_populates="schedules")
    visit: Mapped["Visit"] = relationship("Visit", back_populates="schedules")

    __table_args__ = (
        CheckConstraint("status IN ('BOOKED','RELEASED','COMPLETED','CANCELLED')", name="ck_tech_sched_status"),
        UniqueConstraint("booking_lock_key", name="uq_technician_active_slot"),
        Index("ix_tech_sched_lookup", "technician_id", "schedule_date", "slot_start", "slot_end"),
    )


class DoNotCall(Base):
    __tablename__ = "do_not_call"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(32), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    phone: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    call_id: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    customer: Mapped["Customer"] = relationship("Customer", back_populates="do_not_call_entry")


class HumanHandoff(Base):
    __tablename__ = "human_handoffs"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    customer_id: Mapped[str] = mapped_column(String(32), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    visit_id: Mapped[Optional[str]] = mapped_column(String(32), ForeignKey("visits.id", ondelete="SET NULL"), nullable=True, index=True)
    call_id: Mapped[Optional[str]] = mapped_column(String(40), nullable=True, index=True)
    thread_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    urgency: Mapped[str] = mapped_column(String(16), nullable=False, default="normal", index=True)
    transcript: Mapped[str] = mapped_column(Text, nullable=False)
    extracted_details: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    agent_recommendation: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_slot: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    suggested_technician_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="OPEN", index=True)
    operator_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    customer: Mapped["Customer"] = relationship("Customer")
    visit: Mapped[Optional["Visit"]] = relationship("Visit")

    __table_args__ = (
        CheckConstraint("status IN ('OPEN','APPROVED','REJECTED','RESOLVED')", name="ck_handoff_status"),
        CheckConstraint("urgency IN ('normal','urgent')", name="ck_handoff_urgency"),
    )
