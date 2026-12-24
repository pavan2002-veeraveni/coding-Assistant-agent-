import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { DiffEditor } from "@monaco-editor/react";
import { apiRequest } from "../services/api";
import type { AgentRun, PatchAttempt } from "../types";
import { ErrorState, LoadingState, StatusBadge } from "../components/StatusBadge";

interface DiffBundle {
  run_id: string;
  status: string;
  final_diff: string;
  changed_files: string[];
  diff_lines_added: number;
  diff_lines_deleted: number;
  patch_attempts: PatchAttempt[];
}

function splitUnifiedDiff(diffText: string): { original: string; modified: string } {
  const orig: string[] = [];
  const mod: string[] = [];
  for (const line of diffText.split("\n")) {
    if (line.startsWith("---") || line.startsWith("+++") || line.startsWith("diff --git") || line.startsWith("index ")) {
      continue;
    }
    if (line.startsWith("@@")) {
      orig.push(`// ${line}`);
      mod.push(`// ${line}`);
    } else if (line.startsWith("-")) {
      orig.push(line.slice(1));
    } else if (line.startsWith("+")) {
      mod.push(line.slice(1));
    } else if (line.startsWith(" ")) {
      orig.push(line.slice(1));
      mod.push(line.slice(1));
    }
  }
  return { original: orig.join("\n"), modified: mod.join("\n") };
}

export const DiffViewerPage: React.FC = () => {
  const runsQ = useQuery({ queryKey: ["agent-runs"], queryFn: () => apiRequest<AgentRun[]>("/agents?limit=40") });
  const [selectedRunId, setSelectedRunId] = useState("");
  const [viewMode, setViewMode] = useState<"split" | "unified">("split");
  const activeRunId = selectedRunId || runsQ.data?.[0]?.id || "";

  const diffQ = useQuery({
    queryKey: ["run-diff", activeRunId],
    queryFn: () => apiRequest<DiffBundle>(`/agents/${activeRunId}/diff`),
    enabled: Boolean(activeRunId),
  });

  if (runsQ.isLoading) return <LoadingState label="Loading runs..." />;
  if (runsQ.error) return <ErrorState message={runsQ.error.message} />;

  const renderDiffLines = (diffText: string) =>
    diffText.split("\n").map((line, i) => {
      let cls = "text-slate-300";
      if (line.startsWith("+") && !line.startsWith("+++")) cls = "bg-emerald-950/60 text-emerald-300";
      else if (line.startsWith("-") && !line.startsWith("---")) cls = "bg-rose-950/60 text-rose-300";
      else if (line.startsWith("@@")) cls = "text-sky-400";
      return (
        <div key={i} className={`whitespace-pre px-3 py-0.5 font-mono text-xs ${cls}`}>
          {line || " "}
        </div>
      );
    });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Patch & Diff Viewer</h1>
          <p className="text-sm text-slate-400">
            Side-by-side original vs modified source, unified diffs, reviewer decisions, and verification status.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded-lg border border-borderline bg-surface p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setViewMode("split")}
              className={`rounded-md px-3 py-1 transition ${
                viewMode === "split" ? "bg-sky-500/20 text-sky-300" : "text-slate-400"
              }`}
            >
              Side-by-Side
            </button>
            <button
              type="button"
              onClick={() => setViewMode("unified")}
              className={`rounded-md px-3 py-1 transition ${
                viewMode === "unified" ? "bg-sky-500/20 text-sky-300" : "text-slate-400"
              }`}
            >
              Unified Diff
            </button>
          </div>
          <select
            value={activeRunId}
            onChange={(e) => setSelectedRunId(e.target.value)}
            className="input w-auto min-w-[260px]"
          >
            {runsQ.data?.map((r) => (
              <option key={r.id} value={r.id}>
                [{r.status}] {r.task_description.slice(0, 50)}
              </option>
            ))}
          </select>
        </div>
      </div>

      {diffQ.isLoading ? (
        <LoadingState label="Loading patch attempts..." />
      ) : !diffQ.data ? (
        <p className="text-sm text-slate-400">No run selected.</p>
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            <div className="card p-4">
              <p className="text-xs text-slate-400">Status</p>
              <div className="mt-1"><StatusBadge value={diffQ.data.status} /></div>
            </div>
            <div className="card p-4">
              <p className="text-xs text-slate-400">Changed Files</p>
              <p className="mt-1 text-lg font-semibold text-white">{diffQ.data.changed_files.length}</p>
            </div>
            <div className="card p-4">
              <p className="text-xs text-slate-400">Lines Added</p>
              <p className="mt-1 text-lg font-semibold text-emerald-400">+{diffQ.data.diff_lines_added}</p>
            </div>
            <div className="card p-4">
              <p className="text-xs text-slate-400">Lines Deleted</p>
              <p className="mt-1 text-lg font-semibold text-rose-400">-{diffQ.data.diff_lines_deleted}</p>
            </div>
          </div>

          {diffQ.data.patch_attempts.length === 0 ? (
            <div className="card text-sm text-slate-400">No patch proposals recorded for this run.</div>
          ) : (
            diffQ.data.patch_attempts.map((att) => {
              const pair = splitUnifiedDiff(att.unified_diff);
              return (
                <div key={att.id} className="card space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs text-slate-400">Proposal #{att.proposal_index}</span>
                      {att.attempt_number > 0 && (
                        <span className="rounded bg-panel px-2 py-0.5 text-xs text-sky-300">
                          Attempt {att.attempt_number}
                        </span>
                      )}
                      <StatusBadge value={att.status} />
                      <StatusBadge value={att.reviewer_decision} />
                      <StatusBadge value={att.reviewer_risk_level} />
                    </div>
                    <span className="font-mono text-xs text-slate-400">
                      +{att.lines_added} / -{att.lines_deleted} • {att.changed_files.join(", ")}
                    </span>
                  </div>
                  <p className="text-sm text-slate-200">{att.hypothesis}</p>
                  {att.reviewer_reason && (
                    <p className="rounded-lg border border-borderline bg-panel/60 px-3 py-2 text-xs text-slate-300">
                      <strong className="text-white">Reviewer:</strong> {att.reviewer_reason}
                    </p>
                  )}
                  {viewMode === "split" ? (
                    <div className="overflow-hidden rounded-lg border border-borderline">
                      <DiffEditor
                        height="200px"
                        theme="vs-dark"
                        language="python"
                        original={pair.original}
                        modified={pair.modified}
                        options={{
                          readOnly: true,
                          minimap: { enabled: false },
                          renderSideBySide: true,
                          fontSize: 12,
                          scrollBeyondLastLine: false,
                        }}
                      />
                    </div>
                  ) : (
                    <div className="overflow-x-auto rounded-lg border border-borderline bg-canvas py-2">
                      {renderDiffLines(att.unified_diff)}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      )}
    </div>
  );
};
