"use client";

import React, { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Clock,
  Mic,
  MicOff,
  Pause,
  Phone,
  PhoneCall,
  PhoneOff,
  Play,
  RotateCcw,
  Send,
  ShieldAlert,
  Square,
  User,
  Volume2,
  VolumeX,
} from "lucide-react";
import { Button, Card, CardBody, CardHeader, StatusBadge } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import {
  isSpeechRecognitionSupported,
  playDtmfTone,
  playRingTone,
  speakText,
  SpeechRecognitionHandle,
  startListening,
  stopSpeaking,
} from "@/lib/voice";
import { AgentRunResult, AppointmentItem, WorkflowEvent } from "@/types/shramii";

const CALL_STATES = [
  "Initiating Call",
  "Ringing",
  "Connected",
  "Playing AI Greeting",
  "Waiting for Customer Response",
  "Processing Customer Response",
  "Detail Collection",
  "Scheduling Decision",
  "Call Completed",
] as const;

type CampaignControl = "idle" | "running" | "paused" | "stopped";

type QueueStatus =
  | "Pending"
  | "Calling"
  | "Confirmed"
  | "Cancelled"
  | "Rescheduled"
  | "No Answer"
  | "Human Review";

interface CallHistoryRow {
  id: string;
  call_id: string;
  customer_id: string;
  customer_name: string;
  visit_id: string | null;
  selected_key: string | null;
  call_outcome: string;
  language: string;
  transcript: string;
  retry_status: string;
  attempt_number: number;
  created_at: string;
}

interface MongoLogDoc {
  customer_id: string;
  call_id: string;
  transcript: Array<{ speaker: string; text: string }> | string;
  extracted_json: Record<string, unknown>;
  agent_decisions: Record<string, unknown>;
  execution_events?: WorkflowEvent[];
  escalation_reason?: string | null;
  human_handoff: boolean;
}

interface CampaignScript {
  selected_key: string | null;
  customer_reply: string;
  no_answer: boolean;
}

function mapVisitToQueueStatus(visitStatus: string, isCalling: boolean): QueueStatus {
  if (isCalling) return "Calling";
  switch (visitStatus) {
    case "CONFIRMED":
      return "Confirmed";
    case "CANCELLED":
    case "DO_NOT_CALL":
      return "Cancelled";
    case "RESCHEDULED":
    case "NEEDS_RESCHEDULE":
      return "Rescheduled";
    case "URGENT_ESCALATED":
    case "HUMAN_HANDOFF":
      return "Human Review";
    default:
      return "Pending";
  }
}

function parseTranscriptText(raw: string): Array<{ speaker: string; text: string }> {
  return raw
    .split(" | ")
    .map((part) => {
      const idx = part.indexOf(":");
      if (idx === -1) return { speaker: "system", text: part };
      return {
        speaker: part.slice(0, idx).trim().toLowerCase(),
        text: part.slice(idx + 1).trim(),
      };
    })
    .filter((m) => m.text);
}

function CallingCampaignContent() {
  const searchParams = useSearchParams();
  const autoStartTriggered = useRef(false);

  const [appointments, setAppointments] = useState<AppointmentItem[]>([]);
  const [calls, setCalls] = useState<CallHistoryRow[]>([]);
  const [mongoLogs, setMongoLogs] = useState<MongoLogDoc[]>([]);
  const [scripts, setScripts] = useState<Record<string, CampaignScript>>({});
  const [selectedCustomerId, setSelectedCustomerId] = useState<string>("CUST_001");

  const [controlState, setControlState] = useState<CampaignControl>("idle");
  const controlRef = useRef<CampaignControl>("idle");
  const [callingCustomerId, setCallingCustomerId] = useState<string | null>(null);
  const [callStateIdx, setCallStateIdx] = useState<number>(-1);
  const [liveResults, setLiveResults] = useState<Record<string, AgentRunResult>>({});
  const [liveMessages, setLiveMessages] = useState<Array<{ speaker: string; text: string }>>([]);

  // Live Voice Simulation state
  const [voiceEnabled, setVoiceEnabled] = useState<boolean>(true);
  const voiceEnabledRef = useRef<boolean>(true);
  const [isAiSpeaking, setIsAiSpeaking] = useState<boolean>(false);
  const [isListening, setIsListening] = useState<boolean>(false);
  const [speechLang, setSpeechLang] = useState<"en-IN" | "hi-IN">("en-IN");
  const [interimSpeech, setInterimSpeech] = useState<string>("");
  const [voiceNotice, setVoiceNotice] = useState<string | null>(null);
  const [interactiveWaiting, setInteractiveWaiting] = useState<boolean>(false);
  const micRef = useRef<SpeechRecognitionHandle | null>(null);
  const [micSupported, setMicSupported] = useState<boolean>(true);

  // Interactive manual simulator controls
  const [manualKey, setManualKey] = useState<string>("1");
  const [manualReply, setManualReply] = useState<string>(
    "My washing machine is making a loud noise. My house is near City Mall. I prefer 2 PM to 4 PM."
  );
  const [manualBusy, setManualBusy] = useState(false);

  useEffect(() => {
    voiceEnabledRef.current = voiceEnabled;
    if (!voiceEnabled) {
      stopSpeaking();
      setIsAiSpeaking(false);
    }
  }, [voiceEnabled]);

  useEffect(() => {
    setMicSupported(isSpeechRecognitionSupported());
    return () => {
      stopSpeaking();
      micRef.current?.stop();
    };
  }, []);

  const updateControl = (next: CampaignControl) => {
    controlRef.current = next;
    setControlState(next);
    if (next === "paused" || next === "stopped") {
      stopSpeaking();
      setIsAiSpeaking(false);
    }
  };

  const speakIfEnabled = useCallback(
    async (text: string, lang: "en-IN" | "hi-IN" = "en-IN") => {
      if (!voiceEnabledRef.current || !text.trim()) return;
      await speakText(text, {
        lang,
        onStart: () => setIsAiSpeaking(true),
        onEnd: () => setIsAiSpeaking(false),
      });
    },
    []
  );

  const loadBackendState = useCallback(async () => {
    const [apptsRes, callsRes, logsRes, scriptsRes] = await Promise.all([
      apiFetch<{ appointments: AppointmentItem[] }>("/api/appointments"),
      apiFetch<{ calls: CallHistoryRow[] }>("/api/calls/history"),
      apiFetch<{ recent_decision_logs: MongoLogDoc[] }>("/api/agent/logs"),
      apiFetch<{ scripts: Record<string, CampaignScript> }>("/api/calls/campaign/scripts"),
    ]);
    const primaryVisits = apptsRes.appointments
      .filter((a) => !a.id.startsWith("VISIT_WL_"))
      .slice(0, 10);
    setAppointments(primaryVisits);
    setCalls(callsRes.calls);
    setMongoLogs(logsRes.recent_decision_logs);
    setScripts(scriptsRes.scripts);
    return primaryVisits;
  }, []);

  useEffect(() => {
    loadBackendState().catch(console.error);
  }, [loadBackendState]);

  const sleepWhileChecking = (ms: number) =>
    new Promise<boolean>((resolve) => {
      setTimeout(() => {
        resolve(controlRef.current === "running");
      }, ms);
    });

  const waitWhilePaused = () =>
    new Promise<boolean>((resolve) => {
      const check = () => {
        if (controlRef.current === "stopped") {
          resolve(false);
        } else if (controlRef.current === "running") {
          resolve(true);
        } else {
          setTimeout(check, 200);
        }
      };
      check();
    });

  const runSingleStepVisualCall = useCallback(
    async (
      appt: AppointmentItem,
      payload: { selected_key: string | null; customer_reply: string; no_answer: boolean },
      isAutoCampaign: boolean
    ) => {
      setInteractiveWaiting(false);
      setSelectedCustomerId(appt.customer_id);
      setCallingCustomerId(appt.customer_id);
      setLiveMessages([]);

      const greeting1 =
        "Hello! This is Shramii Home Appliance Repair. We are calling to confirm your repair visit scheduled for tomorrow.";
      const greeting2 = "Press 1 to confirm, 2 to cancel, or 3 to reschedule.";

      const advanceState = async (idx: number, delayMs: number) => {
        setCallStateIdx(idx);
        if (idx === 1 && voiceEnabledRef.current) {
          playRingTone(380);
        }
        if (idx === 3) {
          setLiveMessages([
            { speaker: "agent", text: greeting1 },
            { speaker: "agent", text: greeting2 },
          ]);
          if (voiceEnabledRef.current) {
            await speakIfEnabled(`${greeting1} ${greeting2}`, "en-IN");
          }
        }
        if (isAutoCampaign) {
          const ok = await sleepWhileChecking(delayMs);
          if (!ok && controlRef.current === "paused") {
            return await waitWhilePaused();
          }
          return controlRef.current === "running";
        }
        await new Promise((r) => setTimeout(r, delayMs));
        return true;
      };

      for (let i = 0; i <= 4; i++) {
        const cont = await advanceState(i, isAutoCampaign ? 220 : 120);
        if (!cont) {
          setCallingCustomerId(null);
          return null;
        }
      }

      if (payload.selected_key && voiceEnabledRef.current) {
        playDtmfTone(payload.selected_key);
      }

      if (!payload.no_answer) {
        const custText = [
          payload.selected_key ? payload.selected_key : null,
          payload.customer_reply || null,
        ]
          .filter(Boolean)
          .join(" — ");
        if (custText) {
          setLiveMessages((prev) => [...prev, { speaker: "customer", text: custText }]);
        }
      }

      // State 5: Processing Customer Response -> real LangGraph backend call
      setCallStateIdx(5);
      const res = await apiFetch<AgentRunResult>("/api/calls/simulate", {
        method: "POST",
        body: JSON.stringify({
          customer_id: appt.customer_id,
          visit_id: appt.id,
          selected_key: payload.selected_key,
          customer_reply: payload.customer_reply,
          no_answer: payload.no_answer,
        }),
      });

      setLiveResults((prev) => ({ ...prev, [appt.customer_id]: res }));
      if (res.conversation_history && res.conversation_history.length > 0) {
        setLiveMessages(res.conversation_history);
      }

      // State 6: Detail Collection
      const ranDetail = (res.execution_events || []).some((e) => e.node === "detail_collection_agent");
      if (ranDetail) {
        setCallStateIdx(6);
        await new Promise((r) => setTimeout(r, isAutoCampaign ? 200 : 100));
      }

      // State 7: Scheduling Decision
      setCallStateIdx(7);
      if (res.agent_output && voiceEnabledRef.current) {
        const outLang =
          (res.extracted_details?.language as string) === "hi" ? "hi-IN" : "en-IN";
        await speakIfEnabled(res.agent_output, outLang);
      } else {
        await new Promise((r) => setTimeout(r, isAutoCampaign ? 200 : 100));
      }

      // State 8: Call Completed
      setCallStateIdx(8);
      setCallingCustomerId(null);
      await loadBackendState();
      return res;
    },
    [loadBackendState, speakIfEnabled]
  );

  // Interactive Live Voice Call: Rings, greets aloud, and pauses at "Waiting for Customer Response" for user mic/keypad!
  const startInteractiveVoiceCall = async () => {
    const activeAppt = appointments.find((a) => a.customer_id === selectedCustomerId);
    if (!activeAppt || controlState === "running") return;

    setVoiceNotice(null);
    setInteractiveWaiting(false);
    setCallingCustomerId(activeAppt.customer_id);
    setLiveMessages([]);

    setCallStateIdx(0);
    await new Promise((r) => setTimeout(r, 250));
    setCallStateIdx(1);
    if (voiceEnabledRef.current) playRingTone(450);
    await new Promise((r) => setTimeout(r, 500));
    setCallStateIdx(2);
    await new Promise((r) => setTimeout(r, 250));

    const greeting1 =
      "Hello! This is Shramii Home Appliance Repair. We are calling to confirm your repair visit scheduled for tomorrow.";
    const greeting2 = "Press 1 to confirm, 2 to cancel, or 3 to reschedule.";
    setCallStateIdx(3);
    setLiveMessages([
      { speaker: "agent", text: greeting1 },
      { speaker: "agent", text: greeting2 },
    ]);
    await speakIfEnabled(`${greeting1} ${greeting2}`, "en-IN");

    // Pause at State 4 so operator/user can speak into microphone or click keypad
    setCallStateIdx(4);
    setInteractiveWaiting(true);
  };

  const submitAfterInteractiveGreeting = async (payload: {
    selected_key: string | null;
    customer_reply: string;
    no_answer: boolean;
  }) => {
    const activeAppt = appointments.find((a) => a.customer_id === selectedCustomerId);
    if (!activeAppt) return;

    setManualBusy(true);
    setInteractiveWaiting(false);
    setCallingCustomerId(activeAppt.customer_id);
    try {
      if (payload.selected_key && voiceEnabledRef.current) {
        playDtmfTone(payload.selected_key);
      }

      if (!payload.no_answer) {
        const custText = [
          payload.selected_key ? payload.selected_key : null,
          payload.customer_reply || null,
        ]
          .filter(Boolean)
          .join(" — ");
        if (custText) {
          setLiveMessages((prev) => [...prev, { speaker: "customer", text: custText }]);
        }
      }

      setCallStateIdx(5);
      const res = await apiFetch<AgentRunResult>("/api/calls/simulate", {
        method: "POST",
        body: JSON.stringify({
          customer_id: activeAppt.customer_id,
          visit_id: activeAppt.id,
          selected_key: payload.selected_key,
          customer_reply: payload.customer_reply,
          no_answer: payload.no_answer,
        }),
      });

      setLiveResults((prev) => ({ ...prev, [activeAppt.customer_id]: res }));
      if (res.conversation_history?.length) {
        setLiveMessages(res.conversation_history);
      }

      if ((res.execution_events || []).some((e) => e.node === "detail_collection_agent")) {
        setCallStateIdx(6);
        await new Promise((r) => setTimeout(r, 150));
      }

      setCallStateIdx(7);
      if (res.agent_output && voiceEnabledRef.current) {
        const outLang =
          (res.extracted_details?.language as string) === "hi" ? "hi-IN" : "en-IN";
        await speakIfEnabled(res.agent_output, outLang);
      }

      setCallStateIdx(8);
      setCallingCustomerId(null);
      await loadBackendState();
    } finally {
      setManualBusy(false);
    }
  };

  const toggleMicListening = () => {
    if (isListening) {
      micRef.current?.stop();
      setIsListening(false);
      setInterimSpeech("");
      return;
    }
    setVoiceNotice(null);
    setInterimSpeech("");
    setIsListening(true);

    const handle = startListening({
      lang: speechLang,
      onInterim: (txt) => setInterimSpeech(txt),
      onFinal: (finalText) => {
        setInterimSpeech("");
        setManualReply(finalText);
        // If user is in an active live voice call, immediately process the spoken reply
        if (interactiveWaiting) {
          submitAfterInteractiveGreeting({
            selected_key: null,
            customer_reply: finalText,
            no_answer: false,
          });
        }
      },
      onError: (msg) => setVoiceNotice(msg),
      onEnd: () => {
        setIsListening(false);
        setInterimSpeech("");
      },
    });
    if (!handle) {
      setIsListening(false);
    } else {
      micRef.current = handle;
    }
  };

  // Queue status computation from backend state
  const queueItems = useMemo(() => {
    const latestCallByCust: Record<string, CallHistoryRow> = {};
    for (const c of calls) {
      if (!latestCallByCust[c.customer_id]) {
        latestCallByCust[c.customer_id] = c;
      }
    }
    return appointments.map((appt) => {
      const latestCall = latestCallByCust[appt.customer_id];
      let qStatus: QueueStatus = mapVisitToQueueStatus(
        appt.status,
        callingCustomerId === appt.customer_id
      );
      if (qStatus === "Pending" && latestCall && latestCall.call_outcome === "NO_ANSWER_RETRY") {
        qStatus = "No Answer";
      }
      if (qStatus === "Pending" && latestCall && latestCall.call_outcome === "INVALID_KEY_CLARIFY") {
        qStatus = "Human Review";
      }
      return { appt, latestCall, queueStatus: qStatus };
    });
  }, [appointments, calls, callingCustomerId]);

  const startOrResumeCampaign = useCallback(
    async (isResume: boolean) => {
      updateControl("running");
      const currentVisits = appointments.length > 0 ? appointments : await loadBackendState();
      const latestCallCustIds = new Set(calls.map((c) => c.customer_id));

      for (const appt of currentVisits) {
        if (controlRef.current === "stopped") break;
        if (controlRef.current === "paused") {
          const ok = await waitWhilePaused();
          if (!ok) break;
        }
        if (isResume && (liveResults[appt.customer_id] || (appt.status !== "PENDING" && latestCallCustIds.has(appt.customer_id)))) {
          continue;
        }
        if (!isResume && liveResults[appt.customer_id]) {
          continue;
        }
        const script = scripts[appt.customer_id] || {
          selected_key: "1",
          customer_reply: "Confirming tomorrow's repair visit.",
          no_answer: false,
        };
        await runSingleStepVisualCall(appt, script, true);
        if (controlRef.current === "running") {
          await sleepWhileChecking(280);
        }
      }

      if (controlRef.current === "running") {
        updateControl("idle");
      }
    },
    [appointments, calls, liveResults, loadBackendState, runSingleStepVisualCall, scripts]
  );

  useEffect(() => {
    if (
      searchParams.get("autostart") === "true" &&
      !autoStartTriggered.current &&
      appointments.length > 0 &&
      Object.keys(scripts).length > 0
    ) {
      autoStartTriggered.current = true;
      startOrResumeCampaign(false);
    }
  }, [appointments.length, scripts, searchParams, startOrResumeCampaign]);

  const handleManualSimulate = async (override?: {
    selected_key: string | null;
    customer_reply: string;
    no_answer: boolean;
  }) => {
    const payload = override || {
      selected_key: manualKey,
      customer_reply: manualReply,
      no_answer: false,
    };
    if (interactiveWaiting) {
      await submitAfterInteractiveGreeting(payload);
      return;
    }
    const activeAppt = appointments.find((a) => a.customer_id === selectedCustomerId);
    if (!activeAppt) return;
    setManualBusy(true);
    try {
      await runSingleStepVisualCall(activeAppt, payload, false);
    } finally {
      setManualBusy(false);
    }
  };

  const handleResetDemo = async () => {
    updateControl("stopped");
    setInteractiveWaiting(false);
    setCallingCustomerId(null);
    setCallStateIdx(-1);
    setLiveResults({});
    setLiveMessages([]);
    await apiFetch("/api/admin/reset", { method: "POST" });
    await loadBackendState();
    updateControl("idle");
  };

  const selectedQueueItem =
    queueItems.find((q) => q.appt.customer_id === selectedCustomerId) || queueItems[0];
  const selectedLive = liveResults[selectedCustomerId];
  const selectedMongo = mongoLogs.find((m) => m.customer_id === selectedCustomerId);

  const displayedMessages = useMemo(() => {
    if (callingCustomerId === selectedCustomerId && liveMessages.length > 0) {
      return liveMessages;
    }
    if (selectedLive?.conversation_history?.length) {
      return selectedLive.conversation_history;
    }
    if (selectedMongo?.transcript) {
      return Array.isArray(selectedMongo.transcript)
        ? selectedMongo.transcript
        : parseTranscriptText(String(selectedMongo.transcript));
    }
    if (selectedQueueItem?.latestCall?.transcript) {
      return parseTranscriptText(selectedQueueItem.latestCall.transcript);
    }
    return [];
  }, [callingCustomerId, selectedCustomerId, liveMessages, selectedLive, selectedMongo, selectedQueueItem]);

  const activeEvents: WorkflowEvent[] = useMemo(() => {
    if (selectedLive?.execution_events) return selectedLive.execution_events;
    if (selectedMongo?.execution_events) return selectedMongo.execution_events;
    return [];
  }, [selectedLive, selectedMongo]);

  const activeDecision =
    selectedLive?.scheduling_decision || selectedMongo?.agent_decisions || null;
  const activeExtracted =
    selectedLive?.extracted_details || selectedMongo?.extracted_json || null;

  const agentCards = useMemo(() => {
    const findEv = (nodeName: string) => activeEvents.find((e) => e.node === nodeName);
    const callingEv = findEv("calling_agent");
    const detailEv = findEv("detail_collection_agent");
    const decisionEv =
      findEv("decision_agent") ||
      findEv("cancellation_handler") ||
      findEv("retry_handler") ||
      findEv("clarification_handler") ||
      findEv("dnc_handler");
    const handoffEv = findEv("human_handoff_node");
    const isCurrentlyCalling = callingCustomerId === selectedCustomerId;

    const callingStatus = callingEv
      ? "Completed"
      : isCurrentlyCalling && callStateIdx >= 0 && callStateIdx <= 5
      ? "Running"
      : "Waiting";

    const detailStatus = detailEv
      ? activeExtracted?.requires_human || activeExtracted?.urgency === "urgent"
        ? "Requires Human"
        : "Completed"
      : isCurrentlyCalling && callStateIdx === 6
      ? "Running"
      : "Waiting";

    const decisionStatus =
      handoffEv || activeDecision?.human_handoff
        ? "Requires Human"
        : decisionEv
        ? "Completed"
        : isCurrentlyCalling && callStateIdx === 7
        ? "Running"
        : "Waiting";

    return [
      {
        title: "CALLING AGENT",
        status: callingStatus,
        duration: callingEv?.duration_ms,
        input: callingEv?.input_summary || null,
        output: callingEv?.output_summary || null,
        decision: callingEv
          ? String((callingEv.output_summary as Record<string, unknown>)?.call_outcome || "")
          : null,
      },
      {
        title: "DETAIL AGENT",
        status: detailStatus,
        duration: detailEv?.duration_ms,
        input: detailEv?.input_summary || null,
        output: activeExtracted || detailEv?.output_summary || null,
        decision: detailEv
          ? activeExtracted?.urgency === "urgent"
            ? "URGENT HAZARD DETECTED"
            : activeExtracted?.contradiction_detected
            ? "CONTRADICTION DETECTED"
            : activeExtracted?.vague_time_detected
            ? "VAGUE TIME DETECTED"
            : `Extracted (${String(activeExtracted?.language || "en").toUpperCase()})`
          : null,
      },
      {
        title: "DECISION AGENT",
        status: decisionStatus,
        duration: decisionEv?.duration_ms,
        input: decisionEv?.input_summary || null,
        output: activeDecision || decisionEv?.output_summary || null,
        decision: activeDecision
          ? `${String(activeDecision.decision || "")}${
              activeDecision.technician_id ? ` → ${String(activeDecision.technician_id)}` : ""
            }`
          : null,
      },
    ];
  }, [activeEvents, activeExtracted, activeDecision, callingCustomerId, selectedCustomerId, callStateIdx]);

  const stats = useMemo(() => {
    const calledCusts = new Set(calls.map((c) => c.customer_id));
    return {
      total: appointments.length,
      completed: appointments.filter((a) => calledCusts.has(a.customer_id)).length,
      confirmed: queueItems.filter((q) => q.queueStatus === "Confirmed").length,
      cancelled: queueItems.filter((q) => q.queueStatus === "Cancelled").length,
      rescheduled: queueItems.filter((q) => q.queueStatus === "Rescheduled").length,
      noAnswer: queueItems.filter((q) => q.queueStatus === "No Answer").length,
      handoffs: queueItems.filter((q) => q.queueStatus === "Human Review").length,
    };
  }, [appointments, calls, queueItems]);

  return (
    <div className="space-y-6">
      {/* Top Campaign Header & Controls */}
      <Card>
        <CardBody className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between p-5">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-xl font-bold text-slate-900">AI Calling Campaign</h2>
              <span className="rounded-full border border-blue-200 bg-blue-50 px-2.5 py-0.5 text-[11px] font-semibold text-blue-700">
                DEMO MODE · Browser Live Voice Simulation
              </span>
              {isAiSpeaking && (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700 animate-pulse">
                  <Volume2 className="h-3 w-3" /> AI Speaking...
                </span>
              )}
            </div>
            <p className="mt-0.5 text-sm text-slate-500">
              Automatically confirm tomorrow&apos;s repair appointments.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="md"
              variant="secondary"
              onClick={() => setVoiceEnabled((v) => !v)}
              title="Toggle AI Text-to-Speech & Ring/DTMF Audio"
            >
              {voiceEnabled ? (
                <>
                  <Volume2 className="h-4 w-4 text-blue-600" />
                  Voice: ON
                </>
              ) : (
                <>
                  <VolumeX className="h-4 w-4 text-slate-400" />
                  Voice: Muted
                </>
              )}
            </Button>

            {controlState === "idle" || controlState === "stopped" ? (
              <Button size="md" onClick={() => startOrResumeCampaign(false)}>
                <Play className="h-4 w-4" />
                Start Campaign
              </Button>
            ) : controlState === "running" ? (
              <Button size="md" variant="secondary" onClick={() => updateControl("paused")}>
                <Pause className="h-4 w-4" />
                Pause Campaign
              </Button>
            ) : (
              <Button size="md" onClick={() => startOrResumeCampaign(true)}>
                <Play className="h-4 w-4" />
                Resume Campaign
              </Button>
            )}

            {(controlState === "running" || controlState === "paused") && (
              <Button
                size="md"
                variant="danger"
                onClick={() => {
                  updateControl("stopped");
                  setCallingCustomerId(null);
                }}
              >
                <Square className="h-3.5 w-3.5" />
                Stop Campaign
              </Button>
            )}

            <Button size="md" variant="secondary" onClick={handleResetDemo}>
              <RotateCcw className="h-3.5 w-3.5" />
              Reset Demo
            </Button>
          </div>
        </CardBody>
      </Card>

      {/* Campaign Statistics Strip */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
        {[
          { label: "Total Customers", val: stats.total },
          { label: "Calls Completed", val: stats.completed },
          { label: "Confirmed", val: stats.confirmed },
          { label: "Cancelled", val: stats.cancelled },
          { label: "Rescheduled", val: stats.rescheduled },
          { label: "No Answer", val: stats.noAnswer },
          { label: "Human Handoffs", val: stats.handoffs },
        ].map((st) => (
          <Card key={st.label}>
            <CardBody className="px-4 py-3">
              <div className="text-[11px] font-medium text-slate-500">{st.label}</div>
              <div className="mt-1 text-xl font-bold text-slate-900">{st.val}</div>
            </CardBody>
          </Card>
        ))}
      </div>

      {/* Main Split: 10-Customer Queue + Live Call Interface */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left: Customer Queue */}
        <Card className="lg:col-span-4">
          <CardHeader
            title={`Customer Call Queue (${queueItems.length})`}
            subtitle="Click any customer to inspect or start a live voice call"
          />
          <CardBody className="p-2 space-y-1.5 max-h-[820px] overflow-y-auto">
            {queueItems.map(({ appt, queueStatus }) => {
              const selected = appt.customer_id === selectedCustomerId;
              const isCalling = callingCustomerId === appt.customer_id;
              return (
                <button
                  key={appt.id}
                  onClick={() => setSelectedCustomerId(appt.customer_id)}
                  className={`w-full text-left rounded-xl border p-3 transition-all ${
                    selected
                      ? "border-blue-500 bg-blue-50/70 shadow-sm"
                      : "border-slate-200 bg-white hover:bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      {isCalling && (
                        <span className="h-2 w-2 rounded-full bg-blue-600 animate-ping shrink-0" />
                      )}
                      <span className="text-xs font-bold text-slate-900 truncate">
                        {appt.customer_name}
                      </span>
                    </div>
                    <StatusBadge
                      value={
                        queueStatus === "Confirmed"
                          ? "CONFIRMED"
                          : queueStatus === "Cancelled"
                          ? "CANCELLED"
                          : queueStatus === "Rescheduled"
                          ? "RESCHEDULED"
                          : queueStatus === "No Answer"
                          ? "NO_ANSWER"
                          : queueStatus === "Human Review"
                          ? "HUMAN_HANDOFF"
                          : queueStatus === "Calling"
                          ? "RESCHEDULED"
                          : "PENDING"
                      }
                    />
                  </div>
                  <div className="mt-1 flex items-center justify-between text-[11px] text-slate-500">
                    <span className="capitalize">
                      {appt.customer_id} · {appt.appliance_type.replace("_", " ")}
                    </span>
                    <span className="font-mono">{appt.time_slot}</span>
                  </div>
                </button>
              );
            })}
          </CardBody>
        </Card>

        {/* Right: Live Call Simulation + Conversation + 3-Agent Execution */}
        <div className="lg:col-span-8 space-y-6">
          {selectedQueueItem && (
            <Card>
              <CardHeader
                title={`Live Call Interface — ${selectedQueueItem.appt.customer_name}`}
                subtitle={`${selectedQueueItem.appt.customer_id} · ${selectedQueueItem.appt.appliance_type.replace("_", " ")} · Tomorrow (${selectedQueueItem.appt.time_slot}) · Fictional Mock: ${selectedQueueItem.appt.customer_phone}`}
                action={
                  <div className="flex items-center gap-2">
                    <Button
                      size="sm"
                      disabled={controlState === "running" || manualBusy}
                      onClick={startInteractiveVoiceCall}
                    >
                      <PhoneCall className="h-3.5 w-3.5" />
                      Start Live Voice Call
                    </Button>
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-700">
                      <Phone className="h-3 w-3 text-blue-600" />
                      {callingCustomerId === selectedCustomerId
                        ? CALL_STATES[callStateIdx] || "Active"
                        : selectedQueueItem.queueStatus}
                    </span>
                  </div>
                }
              />

              <CardBody className="space-y-5">
                {/* 9-Step Live Call State Indicator */}
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                  <div className="mb-2 flex items-center justify-between text-[11px] font-semibold text-slate-500">
                    <span>SIMULATED LIVE VOICE PIPELINE (DEMO MODE — BROWSER TTS & MIC)</span>
                    <span>
                      {callingCustomerId === selectedCustomerId && callStateIdx >= 0
                        ? `Step ${callStateIdx + 1} / ${CALL_STATES.length}`
                        : displayedMessages.length > 0
                        ? "Completed"
                        : "Ready"}
                    </span>
                  </div>
                  <div className="grid grid-cols-3 gap-1.5 sm:grid-cols-9">
                    {CALL_STATES.map((label, idx) => {
                      const isActive =
                        callingCustomerId === selectedCustomerId && callStateIdx === idx;
                      const isDone =
                        (callingCustomerId === selectedCustomerId && callStateIdx > idx) ||
                        (callingCustomerId !== selectedCustomerId && displayedMessages.length > 0);
                      return (
                        <div
                          key={label}
                          className={`rounded-lg border px-2 py-1.5 text-center text-[10px] font-medium transition-all ${
                            isActive
                              ? "border-blue-500 bg-blue-600 text-white animate-pulse shadow-sm"
                              : isDone
                              ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                              : "border-slate-200 bg-white text-slate-400"
                          }`}
                        >
                          {label}
                        </div>
                      );
                    })}
                  </div>
                </div>

                {/* Conversation Bubbles */}
                <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 min-h-[220px] max-h-[340px] overflow-y-auto">
                  {displayedMessages.length === 0 ? (
                    <div className="flex h-40 flex-col items-center justify-center text-center text-xs text-slate-400">
                      <PhoneCall className="mb-2 h-6 w-6 text-slate-300" />
                      <p>
                        Click <strong>Start Live Voice Call</strong> to hear the AI speak and answer using your mic or keypad, or click <strong>Start Campaign</strong> to run all 10 customers.
                      </p>
                    </div>
                  ) : (
                    displayedMessages.map((msg, idx) => {
                      const isCustomer = msg.speaker === "customer";
                      return (
                        <div
                          key={idx}
                          className={`flex items-start gap-2.5 ${
                            isCustomer ? "justify-end" : "justify-start"
                          }`}
                        >
                          {!isCustomer && (
                            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#0B132B] text-white">
                              <Bot className="h-3.5 w-3.5" />
                            </div>
                          )}
                          <div
                            className={`max-w-[80%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed ${
                              isCustomer
                                ? "bg-blue-600 text-white rounded-br-sm"
                                : "border border-slate-200 bg-slate-50 text-slate-800 rounded-bl-sm"
                            }`}
                          >
                            <div
                              className={`mb-0.5 text-[10px] font-semibold uppercase ${
                                isCustomer ? "text-blue-100" : "text-slate-400"
                              }`}
                            >
                              {isCustomer ? "Customer" : "SHRAMII AI"}
                            </div>
                            {msg.text}
                          </div>
                          {isCustomer && (
                            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-blue-100 text-blue-700">
                              <User className="h-3.5 w-3.5" />
                            </div>
                          )}
                        </div>
                      );
                    })
                  )}
                </div>

                {/* Live Interactive Voice Waiting Banner */}
                {interactiveWaiting && (
                  <div className="rounded-xl border border-blue-300 bg-blue-50 px-4 py-3 text-xs text-blue-900 flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium">
                      Call connected &amp; waiting for customer response — speak into your microphone or press a keypad option below.
                    </span>
                    <Button
                      size="sm"
                      variant={isListening ? "danger" : "primary"}
                      onClick={toggleMicListening}
                      disabled={!micSupported}
                    >
                      {isListening ? <MicOff className="h-3.5 w-3.5" /> : <Mic className="h-3.5 w-3.5" />}
                      {isListening ? "Stop Listening" : "Speak Reply Now"}
                    </Button>
                  </div>
                )}

                {interimSpeech && (
                  <div className="rounded-lg border border-blue-200 bg-blue-50/60 px-3 py-2 text-xs text-blue-800">
                    <strong>Listening:</strong> &ldquo;{interimSpeech}&rdquo;
                  </div>
                )}

                {voiceNotice && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                    {voiceNotice}
                  </div>
                )}

                {/* Simulated Keypad & Voice/Text Controls */}
                <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-600">
                      Simulated Keypad &amp; Voice Controls (Triggers Real LangGraph Workflow)
                    </span>
                    <div className="flex flex-wrap gap-1.5">
                      {[
                        { label: "1. Confirm", key: "1", reply: manualReply, noAns: false },
                        { label: "2. Cancel", key: "2", reply: "Please cancel tomorrow's appointment.", noAns: false },
                        { label: "3. Reschedule", key: "3", reply: "Please reschedule my repair to 12 PM to 2 PM near City Mall.", noAns: false },
                        { label: "7. Invalid Key", key: "7", reply: "", noAns: false },
                        { label: "No Answer", key: null, reply: "", noAns: true },
                        { label: "Do Not Call Again", key: null, reply: "Do not call me again.", noAns: false },
                      ].map((btn) => (
                        <Button
                          key={btn.label}
                          size="sm"
                          variant={btn.label === "Do Not Call Again" ? "danger" : "secondary"}
                          disabled={manualBusy || controlState === "running"}
                          onClick={() => {
                            if (btn.key) setManualKey(btn.key);
                            handleManualSimulate({
                              selected_key: btn.key,
                              customer_reply: btn.reply,
                              no_answer: btn.noAns,
                            });
                          }}
                        >
                          {btn.label === "No Answer" && <PhoneOff className="h-3 w-3" />}
                          {btn.label}
                        </Button>
                      ))}
                    </div>
                  </div>

                  {/* Quick Hindi/English sample prompts */}
                  <div className="flex flex-wrap gap-1.5 text-[11px]">
                    <span className="text-slate-500 py-0.5">Sample replies:</span>
                    {[
                      {
                        label: "English Complete",
                        key: "1",
                        text: "My washing machine is making a loud noise. My house is near City Mall. I prefer 2 PM to 4 PM.",
                      },
                      {
                        label: "Hindi Complete",
                        key: "1",
                        text: "Mera fridge thanda nahi kar raha hai. Mera ghar railway station ke paas hai. Mujhe dopahar 12 se 2 baje ka slot chahiye.",
                      },
                      {
                        label: "Urgent Burning Smell",
                        key: "1",
                        text: "There is a burning smell and sparks coming from the appliance!",
                      },
                      {
                        label: "Ambiguous Time",
                        key: "3",
                        text: "Come sometime after lunch, maybe.",
                      },
                    ].map((preset) => (
                      <button
                        key={preset.label}
                        type="button"
                        onClick={() => {
                          setManualKey(preset.key);
                          setManualReply(preset.text);
                        }}
                        className="rounded-full border border-slate-200 bg-white px-2.5 py-0.5 text-slate-600 hover:border-blue-300 hover:text-blue-700"
                      >
                        {preset.label}
                      </button>
                    ))}
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <select
                      value={manualKey}
                      onChange={(e) => setManualKey(e.target.value)}
                      className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    >
                      <option value="1">Key 1</option>
                      <option value="2">Key 2</option>
                      <option value="3">Key 3</option>
                      <option value="7">Key 7</option>
                    </select>
                    <select
                      value={speechLang}
                      onChange={(e) => setSpeechLang(e.target.value as "en-IN" | "hi-IN")}
                      className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                      title="Microphone Speech Language"
                    >
                      <option value="en-IN">Mic: English</option>
                      <option value="hi-IN">Mic: Hindi</option>
                    </select>
                    <input
                      type="text"
                      value={manualReply}
                      onChange={(e) => setManualReply(e.target.value)}
                      placeholder="Speak with mic or type reply in Hindi or English..."
                      className="flex-1 min-w-[200px] rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs focus:border-blue-500 focus:outline-none"
                    />
                    <Button
                      size="sm"
                      variant={isListening ? "danger" : "secondary"}
                      disabled={!micSupported || manualBusy || controlState === "running"}
                      onClick={toggleMicListening}
                      title={micSupported ? "Record voice reply via microphone" : "Speech recognition not supported in this browser"}
                    >
                      {isListening ? <MicOff className="h-3.5 w-3.5" /> : <Mic className="h-3.5 w-3.5" />}
                      {isListening ? "Listening..." : "Mic"}
                    </Button>
                    <Button
                      size="sm"
                      disabled={manualBusy || controlState === "running"}
                      onClick={() => handleManualSimulate()}
                    >
                      <Send className="h-3.5 w-3.5" />
                      {manualBusy ? "Running..." : "Send"}
                    </Button>
                  </div>
                </div>
              </CardBody>
            </Card>
          )}

          {/* Compact 3-Agent Execution Visualization */}
          <Card>
            <CardHeader
              title="LangGraph Multi-Agent Execution Tracker"
              subtitle="Live agent inputs, outputs, decisions, and measured backend execution duration"
              action={
                activeDecision?.human_handoff ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-rose-50 border border-rose-200 px-2.5 py-1 text-[11px] font-semibold text-rose-700">
                    <ShieldAlert className="h-3.5 w-3.5" /> Requires Human Review
                  </span>
                ) : null
              }
            />
            <CardBody className="space-y-4">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                {agentCards.map((ag) => (
                  <div
                    key={ag.title}
                    className={`rounded-xl border p-3.5 space-y-2.5 ${
                      ag.status === "Requires Human"
                        ? "border-rose-300 bg-rose-50/40"
                        : ag.status === "Completed"
                        ? "border-emerald-200 bg-emerald-50/30"
                        : ag.status === "Running"
                        ? "border-blue-400 bg-blue-50/50 animate-pulse"
                        : "border-slate-200 bg-white"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] font-bold tracking-wide text-slate-800">
                        {ag.title}
                      </span>
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          ag.status === "Completed"
                            ? "bg-emerald-100 text-emerald-700"
                            : ag.status === "Requires Human"
                            ? "bg-rose-100 text-rose-700"
                            : ag.status === "Running"
                            ? "bg-blue-100 text-blue-700"
                            : "bg-slate-100 text-slate-500"
                        }`}
                      >
                        {ag.status === "Completed" && <CheckCircle2 className="h-3 w-3" />}
                        {ag.status === "Requires Human" && <AlertTriangle className="h-3 w-3" />}
                        {ag.status === "Waiting" && <Clock className="h-3 w-3" />}
                        {ag.status}
                      </span>
                    </div>

                    {ag.decision && (
                      <div className="rounded-md bg-white border border-slate-200 px-2.5 py-1.5 text-[11px] font-semibold text-slate-800">
                        {ag.decision}
                      </div>
                    )}

                    {ag.duration !== undefined && ag.duration !== null && (
                      <div className="text-[10px] font-mono text-slate-500">
                        Duration: {ag.duration} ms
                      </div>
                    )}

                    {ag.input && (
                      <div>
                        <div className="text-[10px] font-semibold uppercase text-slate-400">Input</div>
                        <pre className="mt-0.5 max-h-20 overflow-auto rounded bg-slate-900 p-2 text-[10px] text-slate-100">
                          {JSON.stringify(ag.input, null, 2)}
                        </pre>
                      </div>
                    )}

                    {ag.output && (
                      <div>
                        <div className="text-[10px] font-semibold uppercase text-slate-400">Output</div>
                        <pre className="mt-0.5 max-h-24 overflow-auto rounded bg-slate-900 p-2 text-[10px] text-slate-100">
                          {JSON.stringify(ag.output, null, 2)}
                        </pre>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </CardBody>
          </Card>
        </div>
      </div>
    </div>
  );
}

export default function CallingCampaignPage() {
  return (
    <Suspense fallback={<div className="text-sm text-slate-500">Loading AI Calling Campaign...</div>}>
      <CallingCampaignContent />
    </Suspense>
  );
}
