"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Play, RotateCcw, Search, XCircle } from "lucide-react";
import { Button, Card, CardBody, CardHeader, StatusBadge } from "@/components/ui";
import { apiFetch } from "@/lib/api";
import { SystemHealth, TestCaseResult } from "@/types/shramii";

interface TestCaseDef {
  case_id: number;
  name: string;
  customer_behaviour: string;
  expected_result: string;
}

interface RagQueryResponse {
  question: string;
  answer_found: boolean;
  answer: string;
  requires_human: boolean;
  handoff_reason: string | null;
  mode: string;
  sources: Array<{ id: string; source: string; score: number; content: string }>;
}

export default function DeveloperDemoPage() {
  const [cases, setCases] = useState<TestCaseDef[]>([]);
  const [results, setResults] = useState<Record<number, TestCaseResult>>({});
  const [runningAll, setRunningAll] = useState(false);
  const [runningCase, setRunningCase] = useState<number | null>(null);

  const [question, setQuestion] = useState("Which appliances do we repair?");
  const [ragResult, setRagResult] = useState<RagQueryResponse | null>(null);
  const [ragBusy, setRagBusy] = useState(false);

  const [health, setHealth] = useState<SystemHealth | null>(null);

  const loadMeta = async () => {
    const [cRes, hRes] = await Promise.all([
      apiFetch<{ cases: TestCaseDef[] }>("/api/tests/cases"),
      apiFetch<SystemHealth>("/api/health"),
    ]);
    setCases(cRes.cases);
    setHealth(hRes);
  };

  useEffect(() => {
    loadMeta().catch(console.error);
  }, []);

  const runOne = async (id: number) => {
    setRunningCase(id);
    try {
      const res = await apiFetch<TestCaseResult>(`/api/tests/run/${id}`, { method: "POST" });
      setResults((p) => ({ ...p, [id]: res }));
    } finally {
      setRunningCase(null);
    }
  };

  const runAll = async () => {
    setRunningAll(true);
    try {
      const res = await apiFetch<{ results: TestCaseResult[] }>("/api/tests/run", { method: "POST" });
      const map: Record<number, TestCaseResult> = {};
      for (const r of res.results) map[r.case_id] = r;
      setResults(map);
    } finally {
      setRunningAll(false);
    }
  };

  const testRag = async (qOverride?: string) => {
    const q = qOverride ?? question;
    if (qOverride) setQuestion(qOverride);
    setRagBusy(true);
    try {
      const res = await apiFetch<RagQueryResponse>("/api/rag/query", {
        method: "POST",
        body: JSON.stringify({ question: q, create_handoff_on_miss: false }),
      });
      setRagResult(res);
    } finally {
      setRagBusy(false);
    }
  };

  const executed = Object.values(results);
  const passed = executed.filter((r) => r.passed).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Developer Demo & Verification</h2>
          <p className="text-xs text-slate-500">
            Compact technical demonstration of the 8 LangGraph test cases, ChromaDB RAG, and system status.
          </p>
        </div>
        <Button
          size="sm"
          variant="secondary"
          onClick={() => apiFetch("/api/admin/reset", { method: "POST" }).then(() => loadMeta())}
        >
          <RotateCcw className="h-3.5 w-3.5" /> Reset Demo Data
        </Button>
      </div>

      {/* System Status Strip */}
      {health && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4 text-xs">
          <Card>
            <CardBody className="p-3">
              <div className="text-slate-500">AI Mode</div>
              <div className="font-semibold text-slate-900 mt-0.5">
                {health.demo_mode ? "Demo Mode (Deterministic)" : health.llm_model}
              </div>
            </CardBody>
          </Card>
          <Card>
            <CardBody className="p-3">
              <div className="text-slate-500">SQL Store</div>
              <div className="font-semibold text-slate-900 mt-0.5">{health.sql_database.backend}</div>
            </CardBody>
          </Card>
          <Card>
            <CardBody className="p-3">
              <div className="text-slate-500">Document Store</div>
              <div className="font-semibold text-slate-900 mt-0.5">{health.mongodb.backend}</div>
            </CardBody>
          </Card>
          <Card>
            <CardBody className="p-3">
              <div className="text-slate-500">Observability</div>
              <div className="font-semibold text-slate-900 mt-0.5">{health.langsmith.mode}</div>
            </CardBody>
          </Card>
        </div>
      )}

      {/* 8 Evaluation Test Cases */}
      <Card>
        <CardHeader
          title="Eight Required Test Scenarios"
          subtitle="Executed end-to-end through the real LangGraph StateGraph"
          action={
            <div className="flex items-center gap-3">
              {executed.length > 0 && (
                <span className="text-xs font-semibold text-emerald-700">
                  {passed} / {executed.length} Passed
                </span>
              )}
              <Button size="sm" onClick={runAll} disabled={runningAll}>
                <Play className="h-3.5 w-3.5" />
                {runningAll ? "Running All..." : "Run All 8 Tests"}
              </Button>
            </div>
          }
        />
        <CardBody className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {cases.map((c) => {
            const res = results[c.case_id];
            return (
              <div key={c.case_id} className="rounded-xl border border-slate-200 p-3.5 space-y-2 text-xs">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="font-semibold text-slate-900">{c.name}</div>
                    <div className="text-slate-500">{c.customer_behaviour}</div>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {res && <StatusBadge value={res.status} />}
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={runningAll || runningCase === c.case_id}
                      onClick={() => runOne(c.case_id)}
                    >
                      Run
                    </Button>
                  </div>
                </div>
                {res && (
                  <div className="rounded-lg bg-slate-50 border border-slate-200 p-2.5 space-y-1">
                    <div className="flex items-center gap-1 font-semibold">
                      {res.passed ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                      ) : (
                        <XCircle className="h-3.5 w-3.5 text-rose-600" />
                      )}
                      <span>{String(res.final_decision?.decision || "")}</span>
                      <span className="text-slate-500 font-normal">
                        (Handoff: {res.human_handoff ? "Yes" : "No"})
                      </span>
                    </div>
                    <div className="text-slate-700">{res.agent_response}</div>
                  </div>
                )}
              </div>
            );
          })}
        </CardBody>
      </Card>

      {/* Compact ChromaDB RAG Tester */}
      <Card>
        <CardHeader
          title="ChromaDB RAG Knowledge Tester"
          subtitle="Answers strictly from FAQ & illustrative price list; escalates unknown repair costs to a human."
        />
        <CardBody className="space-y-3">
          <div className="flex flex-wrap gap-1.5">
            {[
              "Which appliances do we repair?",
              "How can I reschedule?",
              "What should I do if I smell burning from an appliance?",
              "What is the inspection visit fee?",
              "How much will the repair cost?",
            ].map((q) => (
              <button
                key={q}
                onClick={() => testRag(q)}
                className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] text-slate-700 hover:border-blue-300"
              >
                {q}
              </button>
            ))}
          </div>

          <div className="flex gap-2">
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
            />
            <Button size="sm" onClick={() => testRag()} disabled={ragBusy}>
              <Search className="h-3.5 w-3.5" />
              {ragBusy ? "Testing..." : "Query RAG"}
            </Button>
          </div>

          {ragResult && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs space-y-1.5">
              <div className="flex items-center gap-2">
                <StatusBadge value={ragResult.answer_found ? "CONFIRMED" : "HUMAN_HANDOFF"} />
                <span className="text-slate-600">
                  Mode: {ragResult.mode} · Human Handoff: {ragResult.requires_human ? "YES" : "NO"}
                </span>
              </div>
              <div className="text-slate-800">{ragResult.answer}</div>
            </div>
          )}
        </CardBody>
      </Card>
    </div>
  );
}
