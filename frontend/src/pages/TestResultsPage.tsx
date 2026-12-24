import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Play, TestTube2 } from "lucide-react";
import { apiRequest } from "../services/api";
import type { Project, TestExecution } from "../types";
import { ErrorState, LoadingState, StatusBadge } from "../components/StatusBadge";

export const TestResultsPage: React.FC = () => {
  const qc = useQueryClient();
  const projectsQ = useQuery({ queryKey: ["projects"], queryFn: () => apiRequest<Project[]>("/projects") });
  const testsQ = useQuery({ queryKey: ["test-executions"], queryFn: () => apiRequest<TestExecution[]>("/tests?limit=50") });
  const [projectId, setProjectId] = useState("");
  const [target, setTarget] = useState("");
  const activeProjectId = projectId || projectsQ.data?.[0]?.id || "";

  const runMut = useMutation({
    mutationFn: () =>
      apiRequest<TestExecution>("/tests/run", {
        method: "POST",
        body: JSON.stringify({ project_id: activeProjectId, target }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["test-executions"] }),
  });

  if (testsQ.isLoading) return <LoadingState label="Loading test execution history..." />;
  if (testsQ.error) return <ErrorState message={testsQ.error.message} />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-white">Test Execution Results</h1>
        <p className="text-sm text-slate-400">
          Every test run executes inside an isolated non-root Docker sandbox with no network access.
        </p>
      </div>

      <form
        className="card flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          runMut.mutate();
        }}
      >
        <div className="min-w-[220px] flex-1">
          <label className="mb-1 block text-xs text-slate-400">Project</label>
          <select value={activeProjectId} onChange={(e) => setProjectId(e.target.value)} className="input">
            {projectsQ.data?.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </div>
        <div className="min-w-[220px] flex-1">
          <label className="mb-1 block text-xs text-slate-400">Pytest Target (optional)</label>
          <input
            value={target}
            onChange={(e) => setTarget(e.target.value)}
            className="input font-mono text-xs"
            placeholder="tests/test_billing.py"
          />
        </div>
        <button type="submit" disabled={runMut.isPending || !activeProjectId} className="btn-primary">
          <Play className="h-4 w-4" />
          {runMut.isPending ? "Running in Docker..." : "Run Tests"}
        </button>
      </form>

      {runMut.error && <ErrorState message={(runMut.error as Error).message} />}

      <div className="space-y-3">
        {(testsQ.data?.length || 0) === 0 ? (
          <div className="card py-10 text-center text-sm text-slate-400">
            No test executions recorded yet. Select a project above and click "Run Tests".
          </div>
        ) : (
          testsQ.data?.map((tx) => (
            <div key={tx.id} className="card space-y-2 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <TestTube2 className="h-4 w-4 text-sky-400" />
                  <span className="font-mono text-xs text-slate-200">{tx.target || "(full pytest suite)"}</span>
                  <span className="rounded bg-panel px-2 py-0.5 text-[11px] text-slate-400">{tx.phase}</span>
                  <StatusBadge value={tx.passed ? "passed" : "failed"} />
                </div>
                <div className="flex items-center gap-3 text-xs text-slate-400">
                  <span>exit={tx.exit_code}</span>
                  <span>{tx.duration_seconds.toFixed(2)}s</span>
                </div>
              </div>
              <pre className="max-h-40 overflow-auto rounded-lg border border-borderline bg-canvas p-3 font-mono text-[11px] text-slate-300">
                {tx.output_tail}
              </pre>
            </div>
          ))
        )}
      </div>
    </div>
  );
};
