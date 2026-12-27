"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  CalendarCheck,
  CalendarX,
  Clock,
  PhoneCall,
  UserCheck,
  Wrench,
} from "lucide-react";
import { Button, Card, CardBody, CardHeader, StatusBadge } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { AppointmentItem, HandoffItem, OverviewResponse } from "@/types/shramii";

interface CallHistoryRow {
  id: string;
  call_id: string;
  customer_id: string;
  customer_name: string;
  selected_key: string | null;
  call_outcome: string;
  created_at: string;
}

export default function DashboardPage() {
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [appointments, setAppointments] = useState<AppointmentItem[]>([]);
  const [handoffs, setHandoffs] = useState<HandoffItem[]>([]);
  const [calls, setCalls] = useState<CallHistoryRow[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      apiFetch<OverviewResponse>("/api/overview"),
      apiFetch<{ appointments: AppointmentItem[] }>("/api/appointments"),
      apiFetch<{ handoffs: HandoffItem[] }>("/api/handoffs"),
      apiFetch<{ calls: CallHistoryRow[] }>("/api/calls/history"),
    ])
      .then(([ov, appts, ho, ch]) => {
        setOverview(ov);
        setAppointments(appts.appointments);
        setHandoffs(ho.handoffs);
        setCalls(ch.calls);
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  if (loading && !overview) {
    return <div className="text-sm text-slate-500">Loading Tomorrow&apos;s Repair Operations...</div>;
  }

  if (!overview) {
    return (
      <Card>
        <CardBody className="text-sm text-rose-600">
          Backend API unreachable. Start FastAPI on port 8000.
        </CardBody>
      </Card>
    );
  }

  const k = overview.kpis;
  const pendingCount = appointments.filter((a) => a.status === "PENDING").length;
  const attentionCount = k.unanswered_calls + k.human_handoffs;
  const availableTechs = overview.technician_workload.filter((t) => t.available > 0).length;
  const urgentHandoffs = handoffs.filter((h) => h.status === "OPEN" || h.urgency === "urgent");

  const stats = [
    { label: "Total Scheduled Visits", value: k.total_appointments, icon: CalendarCheck, tone: "text-blue-600 bg-blue-50" },
    { label: "Confirmed Visits", value: k.confirmed_appointments, icon: CalendarCheck, tone: "text-emerald-600 bg-emerald-50" },
    { label: "Pending Confirmations", value: pendingCount, icon: Clock, tone: "text-amber-600 bg-amber-50" },
    { label: "Cancelled Visits", value: k.cancelled_appointments, icon: CalendarX, tone: "text-slate-600 bg-slate-100" },
    { label: "Calls Requiring Attention", value: attentionCount, icon: UserCheck, tone: "text-rose-600 bg-rose-50" },
    { label: "Available Technicians", value: `${availableTechs} / ${k.total_technicians}`, icon: Wrench, tone: "text-indigo-600 bg-indigo-50" },
  ];

  return (
    <div className="space-y-6">
      {/* Hero Header + Single Primary CTA */}
      <Card className="border-blue-100 bg-gradient-to-r from-white to-blue-50/40">
        <CardBody className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between p-6">
          <div className="space-y-1 max-w-2xl">
            <h2 className="text-xl font-bold tracking-tight text-slate-900">
              Tomorrow&apos;s Repair Operations
            </h2>
            <p className="text-sm text-slate-600">
              SHRAMII AI automatically calls customers, confirms their repair visits, collects service information, and intelligently schedules technicians.
            </p>
          </div>
          <Link href="/campaigns?autostart=true" className="shrink-0">
            <Button size="md" className="px-5 py-2.5 shadow-sm">
              <PhoneCall className="h-4 w-4" />
              Start Calling Campaign
              <ArrowRight className="h-4 w-4" />
            </Button>
          </Link>
        </CardBody>
      </Card>

      {/* Essential Operational Stats */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
        {stats.map((s) => {
          const Icon = s.icon;
          return (
            <Card key={s.label}>
              <CardBody className="p-4">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-medium text-slate-500">{s.label}</span>
                  <div className={`rounded-lg p-1.5 ${s.tone}`}>
                    <Icon className="h-4 w-4" />
                  </div>
                </div>
                <div className="mt-2.5 text-2xl font-bold text-slate-900">{s.value}</div>
              </CardBody>
            </Card>
          );
        })}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Urgent Cases Requiring Attention */}
        <Card>
          <CardHeader
            title="Urgent Cases Requiring Attention"
            subtitle="Safety escalations, ambiguous times, or unanswered questions"
            action={
              <Link href="/handoffs" className="text-xs font-medium text-blue-600 hover:underline">
                Open Human Review →
              </Link>
            }
          />
          <CardBody className="space-y-2.5">
            {urgentHandoffs.length === 0 ? (
              <div className="rounded-lg border border-dashed border-slate-200 p-5 text-center text-xs text-slate-500">
                No urgent or open human review cases right now.
              </div>
            ) : (
              urgentHandoffs.slice(0, 4).map((h) => (
                <div
                  key={h.id}
                  className="flex items-start justify-between gap-3 rounded-lg border border-slate-200 p-3 text-xs"
                >
                  <div className="space-y-0.5">
                    <div className="flex items-center gap-2 font-semibold text-slate-900">
                      <AlertTriangle
                        className={`h-3.5 w-3.5 ${
                          h.urgency === "urgent" ? "text-rose-600" : "text-amber-600"
                        }`}
                      />
                      <span>{h.customer_name}</span>
                      <StatusBadge value={h.urgency} />
                    </div>
                    <p className="text-slate-600">{h.reason}</p>
                  </div>
                  <StatusBadge value={h.status} />
                </div>
              ))
            )}
          </CardBody>
        </Card>

        {/* Recent Campaign Activity */}
        <Card>
          <CardHeader
            title="Recent Campaign Activity"
            subtitle="Latest simulated confirmation calls processed by LangGraph"
            action={
              <Link href="/campaigns" className="text-xs font-medium text-blue-600 hover:underline">
                Go to Campaign →
              </Link>
            }
          />
          <CardBody className="space-y-2.5">
            {calls.length === 0 ? (
              <div className="rounded-lg border border-dashed border-slate-200 p-5 text-center text-xs text-slate-500">
                No calls completed yet. Start a campaign to call tomorrow&apos;s customers.
              </div>
            ) : (
              calls.slice(0, 5).map((c) => (
                <div
                  key={c.id}
                  className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50/70 px-3 py-2.5 text-xs"
                >
                  <div>
                    <div className="font-semibold text-slate-900">{c.customer_name}</div>
                    <div className="text-[11px] text-slate-500">
                      {c.call_id} {c.selected_key ? `· Key ${c.selected_key}` : ""}
                    </div>
                  </div>
                  <StatusBadge value={c.call_outcome} />
                </div>
              ))
            )}
          </CardBody>
        </Card>
      </div>

      {/* Upcoming Repair Appointments */}
      <Card>
        <CardHeader
          title="Upcoming Repair Appointments"
          subtitle="Tomorrow's scheduled visits synced with technician availability"
          action={
            <Link href="/appointments" className="text-xs font-medium text-blue-600 hover:underline">
              View All Appointments & Schedules →
            </Link>
          }
        />
        <CardBody className="p-0 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-slate-600">
              <tr>
                <th className="px-4 py-2.5 font-semibold">Customer</th>
                <th className="px-4 py-2.5 font-semibold">Appliance & Issue</th>
                <th className="px-4 py-2.5 font-semibold">Time Slot</th>
                <th className="px-4 py-2.5 font-semibold">Technician</th>
                <th className="px-4 py-2.5 font-semibold">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {appointments.slice(0, 6).map((a) => (
                <tr key={a.id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5">
                    <div className="font-medium text-slate-900">{a.customer_name}</div>
                    <div className="text-[11px] text-slate-500">{a.address_landmark}</div>
                  </td>
                  <td className="px-4 py-2.5">
                    <div className="capitalize font-medium text-slate-800">
                      {a.appliance_type.replace("_", " ")}
                    </div>
                    <div className="text-[11px] text-slate-500 truncate max-w-xs">
                      {a.problem_description}
                    </div>
                  </td>
                  <td className="px-4 py-2.5 font-mono">{a.time_slot}</td>
                  <td className="px-4 py-2.5 text-slate-700">{a.technician_name}</td>
                  <td className="px-4 py-2.5">
                    <StatusBadge value={a.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardBody>
      </Card>
    </div>
  );
}
