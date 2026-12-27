"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Calendar,
  CheckCircle2,
  Clock,
  RefreshCw,
  Search,
  ShieldAlert,
  Users,
} from "lucide-react";
import { Button, Card, CardBody, CardHeader, StatusBadge } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import {
  AppointmentItem,
  TechnicianScheduleColumn,
  WaitingListItem,
} from "@/types/shramii";

type TabKey = "appointments" | "schedule" | "waiting-list";

export default function UnifiedAppointmentsPage() {
  const [tab, setTab] = useState<TabKey>("appointments");
  const [appointments, setAppointments] = useState<AppointmentItem[]>([]);
  const [technicians, setTechnicians] = useState<TechnicianScheduleColumn[]>([]);
  const [scheduleDate, setScheduleDate] = useState<string>("");
  const [waitingList, setWaitingList] = useState<WaitingListItem[]>([]);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [conflictResult, setConflictResult] = useState<Record<string, unknown> | null>(null);

  const loadAll = useCallback(async () => {
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (statusFilter) params.set("status", statusFilter);

    const [apptRes, schedRes, waitRes] = await Promise.all([
      apiFetch<{ appointments: AppointmentItem[] }>(`/api/appointments?${params.toString()}`),
      apiFetch<{ schedule_date: string; technicians: TechnicianScheduleColumn[] }>("/api/technicians/schedule"),
      apiFetch<{ waiting_list: WaitingListItem[] }>("/api/waiting-list"),
    ]);
    setAppointments(apptRes.appointments);
    setScheduleDate(schedRes.schedule_date);
    setTechnicians(schedRes.technicians);
    setWaitingList(waitRes.waiting_list);
  }, [search, statusFilter]);

  useEffect(() => {
    loadAll().catch(console.error);
  }, [loadAll]);

  const updateVisitStatus = async (visitId: string, status: string) => {
    setBusyId(visitId);
    try {
      await apiFetch(`/api/appointments/${visitId}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      await loadAll();
    } finally {
      setBusyId(null);
    }
  };

  const verifyDoubleBookingGuard = async () => {
    const res = await apiFetch<Record<string, unknown>>(
      "/api/technicians/test-double-booking",
      { method: "POST" }
    );
    setConflictResult(res);
  };

  return (
    <div className="space-y-6">
      {/* Simple Page Header + 3 Tabs */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Appointments & Scheduling</h2>
          <p className="text-xs text-slate-500">
            Manage tomorrow&apos;s visits, 3 technician schedules, and 4 waiting-list allocations in one place.
          </p>
        </div>

        <div className="inline-flex rounded-xl border border-slate-200 bg-white p-1 shadow-sm">
          {[
            { id: "appointments" as TabKey, label: `Appointments (${appointments.length})`, icon: Calendar },
            { id: "schedule" as TabKey, label: `Technician Schedule (${technicians.length})`, icon: Clock },
            { id: "waiting-list" as TabKey, label: `Waiting List (${waitingList.length})`, icon: Users },
          ].map((t) => {
            const Icon = t.icon;
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                onClick={() => setTab(t.id)}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                  active
                    ? "bg-blue-600 text-white"
                    : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {t.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Tab 1: Appointments */}
      {tab === "appointments" && (
        <Card>
          <CardHeader
            title={`Scheduled Repair Visits (${appointments.length})`}
            subtitle="Includes initial visits and any slots newly allocated from the waiting list."
            action={
              <div className="flex flex-wrap items-center gap-2">
                <div className="relative">
                  <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
                  <input
                    type="text"
                    placeholder="Search customer or issue..."
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && loadAll()}
                    className="rounded-lg border border-slate-300 pl-8 pr-3 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
                  />
                </div>
                <select
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                >
                  <option value="">All Statuses</option>
                  <option value="PENDING">PENDING</option>
                  <option value="CONFIRMED">CONFIRMED</option>
                  <option value="RESCHEDULED">RESCHEDULED</option>
                  <option value="NEEDS_RESCHEDULE">NEEDS_RESCHEDULE</option>
                  <option value="CANCELLED">CANCELLED</option>
                  <option value="URGENT_ESCALATED">URGENT_ESCALATED</option>
                  <option value="HUMAN_HANDOFF">HUMAN_HANDOFF</option>
                </select>
                <Button size="sm" variant="secondary" onClick={loadAll}>
                  <RefreshCw className="h-3.5 w-3.5" /> Refresh
                </Button>
              </div>
            }
          />
          <CardBody className="p-0 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
                <tr>
                  <th className="px-4 py-3 font-semibold">Customer</th>
                  <th className="px-4 py-3 font-semibold">Appliance & Issue</th>
                  <th className="px-4 py-3 font-semibold">Time Slot</th>
                  <th className="px-4 py-3 font-semibold">Technician</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                  <th className="px-4 py-3 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {appointments.map((a) => (
                  <tr key={a.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900">{a.customer_name}</div>
                      <div className="text-[11px] text-slate-500">
                        {a.customer_id} · {a.address_landmark}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="capitalize font-medium text-slate-800">
                        {a.appliance_type.replace("_", " ")}
                      </div>
                      <div className="text-[11px] text-slate-500 max-w-xs">
                        {a.problem_description}
                      </div>
                    </td>
                    <td className="px-4 py-3 font-mono">{a.time_slot}</td>
                    <td className="px-4 py-3 text-slate-700">{a.technician_name}</td>
                    <td className="px-4 py-3">
                      <StatusBadge value={a.status} />
                    </td>
                    <td className="px-4 py-3 text-right space-x-1.5 whitespace-nowrap">
                      {a.status !== "CONFIRMED" && a.status !== "CANCELLED" && (
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={busyId === a.id}
                          onClick={() => updateVisitStatus(a.id, "CONFIRMED")}
                        >
                          Confirm
                        </Button>
                      )}
                      {a.status !== "CANCELLED" && (
                        <Button
                          size="sm"
                          variant="ghost"
                          disabled={busyId === a.id}
                          onClick={() => updateVisitStatus(a.id, "CANCELLED")}
                        >
                          Cancel & Free Slot
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardBody>
        </Card>
      )}

      {/* Tab 2: Technician Schedule */}
      {tab === "schedule" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs text-slate-600">
              Schedule Date: <span className="font-mono font-semibold text-slate-900">{scheduleDate}</span> · Protected by atomic locking & unique slot constraints.
            </div>
            <Button size="sm" variant="secondary" onClick={verifyDoubleBookingGuard}>
              <ShieldAlert className="h-3.5 w-3.5 text-blue-600" />
              Test Double-Booking Guard
            </Button>
          </div>

          {conflictResult && (
            <Card className="border-emerald-200 bg-emerald-50/50">
              <CardBody className="flex items-center gap-2.5 text-xs text-emerald-900 py-3">
                <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
                <span>
                  <strong>Double-Booking Blocked:</strong> {String(conflictResult.guard_message || "")}
                </span>
              </CardBody>
            </Card>
          )}

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
            {technicians.map((t) => (
              <Card key={t.technician_id}>
                <CardHeader
                  title={`${t.name} (${t.technician_id})`}
                  subtitle={`Workload: ${t.current_workload}/${t.max_daily_workload} · ${t.skills.map((s) => s.replace("_", " ")).join(", ")}`}
                />
                <CardBody className="space-y-4">
                  <div className="space-y-2">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                      Assigned Appointments
                    </div>
                    {t.assigned_appointments.map((a) => (
                      <div
                        key={a.visit_id}
                        className="rounded-lg border border-slate-200 bg-white p-3"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-mono text-xs font-bold text-blue-700">{a.slot}</span>
                          <StatusBadge value={a.visit_status} />
                        </div>
                        <div className="mt-1 text-xs font-semibold text-slate-900">
                          {a.customer_name}
                        </div>
                        <div className="text-[11px] text-slate-500">
                          {a.appliance_type.replace("_", " ")} · {a.customer_landmark}
                        </div>
                      </div>
                    ))}
                  </div>

                  <div>
                    <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                      Available Slots
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {t.free_slots.length > 0 ? (
                        t.free_slots.map((s) => (
                          <span
                            key={s}
                            className="rounded-md border border-emerald-200 bg-emerald-50 px-2 py-1 font-mono text-[11px] text-emerald-700"
                          >
                            {s}
                          </span>
                        ))
                      ) : (
                        <span className="text-xs text-slate-400">Fully booked</span>
                      )}
                    </div>
                  </div>
                </CardBody>
              </Card>
            ))}
          </div>
        </div>
      )}

      {/* Tab 3: Waiting List */}
      {tab === "waiting-list" && (
        <Card>
          <CardHeader
            title={`Waiting List Queue (${waitingList.length})`}
            subtitle="Automatically matched to cancelled slots by appliance skill, priority, and landmark."
            action={
              <Button size="sm" variant="secondary" onClick={loadAll}>
                <RefreshCw className="h-3.5 w-3.5" /> Refresh
              </Button>
            }
          />
          <CardBody className="space-y-3">
            {waitingList.map((w) => (
              <div
                key={w.id}
                className="rounded-xl border border-slate-200 bg-white p-4 space-y-1.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-slate-600">{w.id}</span>
                    <span className="text-sm font-semibold text-slate-900">{w.customer_name}</span>
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                      Priority #{w.priority}
                    </span>
                  </div>
                  <StatusBadge value={w.status} />
                </div>
                <div className="text-xs text-slate-700">
                  <strong className="capitalize">{w.appliance_type.replace("_", " ")}:</strong>{" "}
                  {w.problem_description}
                </div>
                <div className="text-[11px] text-slate-500">
                  {w.address_landmark} · Preferred: {w.preferred_time}
                </div>
                {w.allocation_reason && (
                  <div className="mt-2 inline-flex items-start gap-1.5 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs text-emerald-800">
                    <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" />
                    <span>
                      <strong>Allocated ({w.allocated_visit_id} → {w.allocated_technician_name}):</strong>{" "}
                      {w.allocation_reason}
                    </span>
                  </div>
                )}
              </div>
            ))}
          </CardBody>
        </Card>
      )}
    </div>
  );
}
