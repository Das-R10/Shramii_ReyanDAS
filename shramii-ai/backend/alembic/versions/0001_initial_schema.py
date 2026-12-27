"""Initial Shramii AI relational schema for all 8 core tables.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-27
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "customers",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("phone", sa.String(32), nullable=False),
        sa.Column("address", sa.String(255), nullable=False),
        sa.Column("landmark", sa.String(180), nullable=False),
        sa.Column("preferred_language", sa.String(10), nullable=False, server_default="en"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_customers_phone", "customers", ["phone"])

    op.create_table(
        "technicians",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("phone", sa.String(32), nullable=False),
        sa.Column("skills", sa.JSON(), nullable=False),
        sa.Column("available_slots", sa.JSON(), nullable=False),
        sa.Column("service_areas", sa.JSON(), nullable=False),
        sa.Column("max_daily_workload", sa.Integer(), nullable=False, server_default="4"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("max_daily_workload > 0", name="ck_technician_positive_workload"),
    )

    op.create_table(
        "visits",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("customer_id", sa.String(32), sa.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("technician_id", sa.String(32), sa.ForeignKey("technicians.id", ondelete="SET NULL"), nullable=True),
        sa.Column("appliance_type", sa.String(64), nullable=False),
        sa.Column("problem_description", sa.Text(), nullable=False),
        sa.Column("address_landmark", sa.String(255), nullable=False),
        sa.Column("visit_date", sa.Date(), nullable=False),
        sa.Column("slot_start", sa.String(10), nullable=True),
        sa.Column("slot_end", sa.String(10), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="PENDING"),
        sa.Column("urgency", sa.String(16), nullable=False, server_default="normal"),
        sa.Column("language", sa.String(10), nullable=False, server_default="en"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('PENDING','CONFIRMED','CANCELLED','RESCHEDULED','NEEDS_RESCHEDULE','URGENT_ESCALATED','HUMAN_HANDOFF','COMPLETED','DO_NOT_CALL')",
            name="ck_visits_status",
        ),
        sa.CheckConstraint("urgency IN ('normal','urgent')", name="ck_visits_urgency"),
    )
    op.create_index("ix_visits_date_status", "visits", ["visit_date", "status"])

    op.create_table(
        "waiting_list",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("customer_id", sa.String(32), sa.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("appliance_type", sa.String(64), nullable=False),
        sa.Column("problem_description", sa.Text(), nullable=False),
        sa.Column("address_landmark", sa.String(255), nullable=False),
        sa.Column("preferred_date", sa.Date(), nullable=False),
        sa.Column("preferred_slot_start", sa.String(10), nullable=False),
        sa.Column("preferred_slot_end", sa.String(10), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(24), nullable=False, server_default="WAITING"),
        sa.Column("allocated_visit_id", sa.String(32), sa.ForeignKey("visits.id", ondelete="SET NULL"), nullable=True),
        sa.Column("allocated_technician_id", sa.String(32), sa.ForeignKey("technicians.id", ondelete="SET NULL"), nullable=True),
        sa.Column("allocation_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('WAITING','ALLOCATED','CANCELLED')", name="ck_waiting_list_status"),
        sa.CheckConstraint("priority >= 1", name="ck_waiting_list_priority"),
    )

    op.create_table(
        "call_responses",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("call_id", sa.String(40), nullable=False, unique=True),
        sa.Column("customer_id", sa.String(32), sa.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("visit_id", sa.String(32), sa.ForeignKey("visits.id", ondelete="SET NULL"), nullable=True),
        sa.Column("selected_key", sa.String(16), nullable=True),
        sa.Column("call_outcome", sa.String(40), nullable=False),
        sa.Column("language", sa.String(10), nullable=False, server_default="en"),
        sa.Column("transcript", sa.Text(), nullable=False),
        sa.Column("retry_status", sa.String(32), nullable=False, server_default="NONE"),
        sa.Column("attempt_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "technician_schedules",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("technician_id", sa.String(32), sa.ForeignKey("technicians.id", ondelete="CASCADE"), nullable=False),
        sa.Column("visit_id", sa.String(32), sa.ForeignKey("visits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("schedule_date", sa.Date(), nullable=False),
        sa.Column("slot_start", sa.String(10), nullable=False),
        sa.Column("slot_end", sa.String(10), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="BOOKED"),
        sa.Column("booking_lock_key", sa.String(96), nullable=True, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('BOOKED','RELEASED','COMPLETED','CANCELLED')", name="ck_tech_sched_status"),
        sa.UniqueConstraint("booking_lock_key", name="uq_technician_active_slot"),
    )
    op.create_index(
        "ix_tech_sched_lookup",
        "technician_schedules",
        ["technician_id", "schedule_date", "slot_start", "slot_end"],
    )

    op.create_table(
        "do_not_call",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("customer_id", sa.String(32), sa.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("phone", sa.String(32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("call_id", sa.String(40), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "human_handoffs",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("customer_id", sa.String(32), sa.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("visit_id", sa.String(32), sa.ForeignKey("visits.id", ondelete="SET NULL"), nullable=True),
        sa.Column("call_id", sa.String(40), nullable=True),
        sa.Column("thread_id", sa.String(64), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("urgency", sa.String(16), nullable=False, server_default="normal"),
        sa.Column("transcript", sa.Text(), nullable=False),
        sa.Column("extracted_details", sa.JSON(), nullable=False),
        sa.Column("agent_recommendation", sa.Text(), nullable=False),
        sa.Column("suggested_slot", sa.String(32), nullable=True),
        sa.Column("suggested_technician_id", sa.String(32), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="OPEN"),
        sa.Column("operator_notes", sa.Text(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('OPEN','APPROVED','REJECTED','RESOLVED')", name="ck_handoff_status"),
        sa.CheckConstraint("urgency IN ('normal','urgent')", name="ck_handoff_urgency"),
    )


def downgrade() -> None:
    op.drop_table("human_handoffs")
    op.drop_table("do_not_call")
    op.drop_table("technician_schedules")
    op.drop_table("call_responses")
    op.drop_table("waiting_list")
    op.drop_table("visits")
    op.drop_table("technicians")
    op.drop_table("customers")
