"use client";

import React, { useEffect, useState } from "react";
import { AlertTriangle, Check, Eye, Play, RefreshCw, X } from "lucide-react";
import { Button, Card, CardBody, CardHeader, StatusBadge } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { HandoffItem } from "@/types/shramii";

export default function HumanReviewPage() {
  const [handoffs, setHandoffs] = useState<HandoffItem[]>([]);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [notesById, setNotesById] = useState<Record<string, string>>({});
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = async () => {
    const res = await apiFetch<{ handoffs: HandoffItem[] }>("/api/handoffs");
    setHandoffs(res.handoffs);
  };

  useEffect(() => {
    load().catch(console.error);
  }, []);

  const handleAction = async (
    h: HandoffItem,
    action: "APPROVE" | "RESOLVE" | "REJECT",
    resumeWorkflow: boolean
  ) => {
    setBusyId(h.id);
    try {
      await apiFetch(`/api/handoffs/${h.id}/resolve`, {
        method: "POST",
        body: JSON.stringify({
          action,
          operator_notes: notesById[h.id] || `Operator action: ${action}`,
          approved_slot: h.suggested_slot,
          approved_technician_id: h.suggested_technician_id,
          resume_workflow: resumeWorkflow,
        }),
      });
      await load();
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Human Review Queue</h2>
          <p className="text-xs text-slate-500">
            Urgent safety reports, ambiguous customer times, contradictions, and unanswered questions escalated by LangGraph.
          </p>
        </div>
        <Button size="sm" variant="secondary" onClick={load}>
          <RefreshCw className="h-3.5 w-3.5" /> Refresh Queue
        </Button>
      </div>

      {handoffs.length === 0 ? (
        <Card>
          <CardBody className="py-12 text-center text-xs text-slate-500">
            No cases require human review right now. Run a Calling Campaign or trigger an escalation in Developer Demo to see cases here.
          </CardBody>
        </Card>
      ) : (
        <div className="space-y-4">
          {handoffs.map((h) => {
            const isExpanded = expandedId === h.id;
            const ext = h.extracted_details as Record<string, unknown>;
            const issueText =
              (ext?.problem_description as string) ||
              (ext?.appliance_type as string) ||
              "Repair Inquiry";

            return (
              <Card key={h.id}>
                <CardHeader
                  title={`${h.customer_name} (${h.customer_id})`}
                  subtitle={`Issue: ${issueText} · ${h.created_at || ""}`}
                  action={
                    <div className="flex items-center gap-2">
                      <StatusBadge value={h.urgency} />
                      <StatusBadge value={h.status} />
                    </div>
                  }
                />
                <CardBody className="space-y-3 text-xs">
                  <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50/70 p-3 text-slate-800">
                    <AlertTriangle
                      className={`h-4 w-4 shrink-0 mt-0.5 ${
                        h.urgency === "urgent" ? "text-rose-600" : "text-amber-600"
                      }`}
                    />
                    <div>
                      <strong>Reason for Escalation:</strong> {h.reason}
                    </div>
                  </div>

                  <div className="rounded-lg border border-blue-200 bg-blue-50/60 p-3 text-blue-900">
                    <strong>Recommended Action:</strong> {h.agent_recommendation}
                    {h.suggested_slot && (
                      <span className="ml-2 font-mono text-[11px]">
                        [Suggested: {h.suggested_slot} via {h.suggested_technician_id}]
                      </span>
                    )}
                  </div>

                  {isExpanded && (
                    <div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3">
                      <div className="font-semibold text-slate-700">Conversation Transcript</div>
                      <p className="text-slate-700 leading-relaxed">{h.transcript}</p>
                    </div>
                  )}

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => setExpandedId(isExpanded ? null : h.id)}
                    >
                      <Eye className="h-3.5 w-3.5" />
                      {isExpanded ? "Hide Transcript" : "Review Transcript"}
                    </Button>

                    {h.status === "OPEN" ? (
                      <div className="flex flex-wrap items-center gap-2 flex-1 justify-end">
                        <input
                          type="text"
                          placeholder="Operator notes..."
                          value={notesById[h.id] || ""}
                          onChange={(e) =>
                            setNotesById((prev) => ({ ...prev, [h.id]: e.target.value }))
                          }
                          className="min-w-[200px] rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                        />
                        {h.suggested_slot && (
                          <Button
                            size="sm"
                            disabled={busyId === h.id}
                            onClick={() => handleAction(h, "APPROVE", true)}
                          >
                            <Check className="h-3.5 w-3.5" />
                            Approve & Resume Workflow
                          </Button>
                        )}
                        <Button
                          size="sm"
                          variant="secondary"
                          disabled={busyId === h.id}
                          onClick={() => handleAction(h, "RESOLVE", true)}
                        >
                          <Play className="h-3 w-3" />
                          Resolve & Resume
                        </Button>
                        <Button
                          size="sm"
                          variant="danger"
                          disabled={busyId === h.id}
                          onClick={() => handleAction(h, "REJECT", false)}
                        >
                          <X className="h-3.5 w-3.5" />
                          Reject
                        </Button>
                      </div>
                    ) : (
                      <div className="text-[11px] text-slate-500">
                        Resolved ({h.operator_notes || "No notes"})
                      </div>
                    )}
                  </div>
                </CardBody>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
