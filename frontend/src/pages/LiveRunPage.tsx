import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, CheckCircle2, Circle, StopCircle, Wifi } from "lucide-react";
import { apiRequest, buildWsUrl } from "../services/api";
import type { AgentRun, AgentTrace } from "../types";
import { ErrorState, LoadingState, StatusBadge } from "../components/StatusBadge";

const PIPELINE_STAGES = [
  { key: "reproducing_failure", label: "Reproduce" },
  { key: "searching_repo", label: "Search" },
  { key: "reading_files", label: "Read" },
  { key: "proposing_patch", label: "Hypothesize" },
  { key: "reviewing_patch", label: "Review" },
  { key: "applying_patch", label: "Patch" },
  { key: "verifying_tests", label: "Docker Verify" },
  { key: "reverting_patch", label: "Rollback" },
];

export const LiveRunPage: React.FC = () => {
  const { runId = "" } = useParams();
  const qc = useQueryClient();
  const [wsConnected, setWsConnected] = useState(false);

  const runQ = useQuery({
    queryKey: ["agent-run", runId],
    queryFn: () => apiRequest<AgentRun>(`/agents/${runId}`),
    enabled: Boolean(runId),
    refetchInterval: (q) => (q.state.data && ["running", "pending"].includes(q.state.data.status) ? 2000 : false),
  });

  const tracesQ = useQuery({
    queryKey: ["agent-traces", runId],
    queryFn: () => apiRequest<AgentTrace[]>(`/agents/${runId}/traces`),
    enabled: Boolean(runId),
    refetchInterval: () => (runQ.data && ["running", "pending"].includes(runQ.data.status) ? 2000 : false),
  });

  const cancelMut = useMutation({
    mutationFn: () => apiRequest<AgentRun>(`/agents/${runId}/cancel`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["agent-run", runId] }),
  });

  useEffect(() => {
    if (!runId) return;
    const ws = new WebSocket(buildWsUrl(runId));
    ws.onopen = () => setWsConnected(true);
    ws.onclose = () => setWsConnected(false);
    ws.onmessage = () => {
      qc.invalidateQueries({ queryKey: ["agent-traces", runId] });
      qc.invalidateQueries({ queryKey: ["agent-run", runId] });
    };
    return () => ws.close();
  }, [runId, qc]);

  if (runQ.isLoading) return <LoadingState label="Loading execution monitor..." />;
  if (runQ.error || !runQ.data) return <ErrorState message={runQ.error?.message || "Run not found."} />;

  const run = runQ.data;
  const traces = tracesQ.data || [];
  const remaining = Math.max(0, run.max_attempts - run.patch_attempts_count);
  const visitedStates = new Set(traces.map((t) => t.agent_state));
  const latestTrace = traces[traces.length - 1];
  const latestHypothesis = [...traces].reverse().find((t) => t.event_type === "hypothesis")?.tool_output || "—";

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link to="/assistant" className="mb-1 inline-flex items-center gap-1 text-xs text-sky-400 hover:underline">
            <ArrowLeft className="h-3 w-3" /> Back to Assistant
          </Link>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-xl font-semibold text-white">Live Execution Monitor</h1>
            <StatusBadge value={run.status} />
            <span className="rounded bg-panel px-2 py-0.5 font-mono text-[11px] text-sky-300">
              {run.provider_mode} / {run.model_name}
            </span>
            <span className="inline-flex items-center gap-1 text-[11px] text-slate-400">
              <Wifi className={`h-3 w-3 ${wsConnected ? "text-emerald-400" : "text-slate-500"}`} />
              {wsConnected ? "WS Live" : "Polling"}
            </span>
          </div>
          <p className="mt-1 text-sm text-slate-300">{run.task_description}</p>
        </div>
        {["pending", "running"].includes(run.status) && (
          <button onClick={() => cancelMut.mutate()} className="btn-secondary text-rose-300">
            <StopCircle className="h-4 w-4" /> Cancel Run
          </button>
        )}
      </div>

      {/* Visual Agent Loop Pipeline */}
      <div className="card p-4">
        <p className="mb-3 text-[11px] font-semibold uppercase tracking-wide text-slate-400">Agent Loop Pipeline</p>
        <div className="flex flex-wrap items-center gap-2">
          {PIPELINE_STAGES.map((stage) => {
            const visited = visitedStates.has(stage.key);
            const active = latestTrace?.agent_state === stage.key;
            return (
              <div
                key={stage.key}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs ${
                  active
                    ? "border-sky-400 bg-sky-500/20 text-sky-200"
                    : visited
                      ? "border-emerald-500/40 bg-emerald-950/30 text-emerald-300"
                      : "border-borderline bg-panel/40 text-slate-500"
                }`}
              >
                {visited ? <CheckCircle2 className="h-3.5 w-3.5" /> : <Circle className="h-3.5 w-3.5" />}
                {stage.label}
              </div>
            );
          })}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
        <div className="card p-4">
          <p className="text-[11px] text-slate-400">Current State</p>
          <p className="mt-1 truncate font-mono text-sm font-semibold text-sky-300">
            {latestTrace?.agent_state || run.status}
          </p>
        </div>
        <div className="card p-4">
          <p className="text-[11px] text-slate-400">Applied / Max</p>
          <p className="mt-1 text-xl font-semibold text-white">
            {run.patch_attempts_count} / {run.max_attempts}
          </p>
        </div>
        <div className="card p-4">
          <p className="text-[11px] text-slate-400">Remaining</p>
          <p className="mt-1 text-xl font-semibold text-sky-300">{remaining}</p>
        </div>
        <div className="card p-4">
          <p className="text-[11px] text-slate-400">Reverts</p>
          <p className="mt-1 text-xl font-semibold text-amber-300">{run.reverts_count}</p>
        </div>
        <div className="card p-4">
          <p className="text-[11px] text-slate-400">Reviewer Rejected</p>
          <p className="mt-1 text-xl font-semibold text-rose-300">{run.reviewer_rejections_count}</p>
        </div>
        <div className="card p-4">
          <p className="text-[11px] text-slate-400">Cost / Tokens</p>
          <p className="mt-1 font-mono text-sm font-semibold text-white">
            ${run.estimated_cost_usd.toFixed(4)}
          </p>
          <p className="text-[10px] text-slate-500">{run.tokens_used} tokens</p>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card">
          <h2 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">Current Hypothesis</h2>
          <p className="text-sm text-slate-200">{latestHypothesis}</p>
        </div>
        <div className="card border-sky-500/30">
          <h2 className="mb-1 text-xs font-semibold uppercase tracking-wide text-sky-400">Final Diagnosis</h2>
          <p className="text-sm text-slate-200">{run.final_diagnosis || "Execution in progress..."}</p>
        </div>
      </div>

      {run.final_diff && (
        <div className="card">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-white">Accepted Unified Diff</h2>
            <Link to="/diffs" className="text-xs text-sky-400 hover:underline">
              Open Side-by-Side Diff Viewer →
            </Link>
          </div>
          <pre className="overflow-x-auto rounded-lg border border-borderline bg-canvas p-4 font-mono text-xs text-emerald-300">
            {run.final_diff}
          </pre>
        </div>
      )}

      <div className="card">
        <h2 className="mb-4 text-base font-semibold text-white">
          Step-by-Step Execution Trace ({traces.length} events)
        </h2>
        <div className="space-y-3">
          {traces.map((evt) => (
            <div key={evt.id} className="rounded-lg border border-borderline bg-panel/40 p-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs text-slate-500">#{evt.sequence_number}</span>
                  <span className="rounded bg-canvas px-2 py-0.5 font-mono text-xs text-sky-300">
                    {evt.agent_state}
                  </span>
                  {evt.tool_name && <span className="font-mono text-xs text-slate-200">{evt.tool_name}</span>}
                  {evt.reviewer_decision && <StatusBadge value={evt.reviewer_decision} />}
                  {evt.rollback_status && <StatusBadge value={evt.rollback_status} />}
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-[11px] text-slate-500">{evt.duration_ms.toFixed(1)} ms</span>
                  <StatusBadge value={evt.status} />
                </div>
              </div>
              {evt.tool_args && Object.keys(evt.tool_args).length > 0 && (
                <pre className="mt-2 overflow-x-auto rounded bg-canvas/70 px-2.5 py-1.5 font-mono text-[11px] text-sky-200/80">
                  args: {JSON.stringify(evt.tool_args)}
                </pre>
              )}
              {evt.tool_output && (
                <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap rounded bg-canvas p-2.5 font-mono text-[11px] text-slate-300">
                  {evt.tool_output}
                </pre>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
