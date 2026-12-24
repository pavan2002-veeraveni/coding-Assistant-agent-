import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Play } from "lucide-react";
import { apiRequest } from "../services/api";
import type { BenchmarkRun, BenchmarkSummary, Project } from "../types";
import { ErrorState, LoadingState, StatusBadge } from "../components/StatusBadge";

export const BenchmarksPage: React.FC = () => {
  const qc = useQueryClient();
  const [reviewerEnabled, setReviewerEnabled] = useState(true);
  const [provider, setProvider] = useState("local_heuristic");

  const projectsQ = useQuery({ queryKey: ["projects"], queryFn: () => apiRequest<Project[]>("/projects") });
  const metricsQ = useQuery({ queryKey: ["benchmark-metrics"], queryFn: () => apiRequest<BenchmarkSummary>("/benchmarks/metrics") });
  const resultsQ = useQuery({
    queryKey: ["benchmark-results", metricsQ.data?.batch_id],
    queryFn: () =>
      apiRequest<BenchmarkRun[]>(
        metricsQ.data?.batch_id ? `/benchmarks/results?batch_id=${metricsQ.data.batch_id}` : "/benchmarks/results"
      ),
    enabled: metricsQ.isSuccess,
  });

  const runMut = useMutation({
    mutationFn: () =>
      apiRequest("/benchmarks/run", {
        method: "POST",
        body: JSON.stringify({
          project_id: projectsQ.data?.[0]?.id,
          runs_per_bug: 3,
          reviewer_enabled: reviewerEnabled,
          provider_override: provider,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["benchmark-metrics"] });
      qc.invalidateQueries({ queryKey: ["benchmark-results"] });
    },
  });

  if (metricsQ.isLoading) return <LoadingState label="Loading benchmark analytics..." />;
  if (metricsQ.error) return <ErrorState message={metricsQ.error.message} />;
  const m = metricsQ.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Seeded Bug Benchmark Analytics</h1>
          <p className="text-sm text-slate-400">
            Five bug categories × 3 executions (15 runs) verified inside Docker sandboxes.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <select
            value={provider}
            onChange={(e) => setProvider(e.target.value)}
            className="input w-auto py-1.5 font-mono text-xs"
          >
            <option value="local_heuristic">local_heuristic (0 cost)</option>
            <option value="gemini">gemini</option>
            <option value="openai">openai</option>
            <option value="anthropic">anthropic</option>
          </select>
          <label className="flex items-center gap-2 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={reviewerEnabled}
              onChange={(e) => setReviewerEnabled(e.target.checked)}
            />
            Reviewer Enabled
          </label>
          <button
            onClick={() => runMut.mutate()}
            disabled={runMut.isPending || !projectsQ.data?.[0]?.id}
            className="btn-primary"
          >
            <Play className="h-4 w-4" />
            {runMut.isPending ? "Running 15 Docker Runs..." : "Run 15-Run Suite"}
          </button>
        </div>
      </div>

      {runMut.error && <ErrorState message={(runMut.error as Error).message} />}

      {!m || m.total_runs === 0 ? (
        <div className="card py-12 text-center text-sm text-slate-400">
          No benchmark executions recorded yet. Click "Run 15-Run Suite" to benchmark all 5 seeded bugs.
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
            <div className="card p-4">
              <p className="text-[11px] text-slate-400">Total Runs</p>
              <p className="mt-1 text-2xl font-semibold text-white">{m.total_runs}</p>
            </div>
            <div className="card p-4">
              <p className="text-[11px] text-slate-400">Resolve Rate</p>
              <p className="mt-1 text-2xl font-semibold text-emerald-400">{m.resolve_rate_pct}%</p>
            </div>
            <div className="card p-4">
              <p className="text-[11px] text-slate-400">Mean Edits</p>
              <p className="mt-1 text-2xl font-semibold text-sky-300">{m.mean_edits}</p>
            </div>
            <div className="card p-4">
              <p className="text-[11px] text-slate-400">Mean Diff Size</p>
              <p className="mt-1 text-2xl font-semibold text-white">{m.mean_diff_size} lines</p>
            </div>
            <div className="card p-4">
              <p className="text-[11px] text-slate-400">Mean Time</p>
              <p className="mt-1 text-2xl font-semibold text-amber-300">{m.mean_execution_time_seconds}s</p>
            </div>
            <div className="card p-4">
              <p className="text-[11px] text-slate-400">Mean Cost</p>
              <p className="mt-1 text-2xl font-semibold text-slate-200">${m.mean_cost_usd.toFixed(4)}</p>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <div className="card">
              <h2 className="mb-4 text-sm font-semibold text-white">Resolve Rate by Bug Class (%)</h2>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={m.per_bug}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e2d4a" />
                    <XAxis dataKey="bug_category" tick={{ fill: "#94a3b8", fontSize: 10 }} />
                    <YAxis domain={[0, 100]} tick={{ fill: "#94a3b8", fontSize: 11 }} />
                    <Tooltip contentStyle={{ backgroundColor: "#0d1424", border: "1px solid #1e2d4a" }} />
                    <Bar dataKey="resolve_rate_pct" name="Resolve %" fill="#38bdf8" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card">
              <h2 className="mb-4 text-sm font-semibold text-white">Mean Applied Edits & Reverts</h2>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={m.per_bug}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e2d4a" />
                    <XAxis dataKey="bug_category" tick={{ fill: "#94a3b8", fontSize: 10 }} />
                    <YAxis tick={{ fill: "#94a3b8", fontSize: 11 }} />
                    <Tooltip contentStyle={{ backgroundColor: "#0d1424", border: "1px solid #1e2d4a" }} />
                    <Bar dataKey="mean_edits" name="Mean Edits" fill="#818cf8" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="mean_reverts" name="Mean Reverts" fill="#fbbf24" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {m.ablation && (m.ablation.with_reviewer || m.ablation.without_reviewer) && (
            <div className="card">
              <h2 className="mb-3 text-base font-semibold text-white">Reviewer Agent Ablation</h2>
              <div className="grid gap-4 md:grid-cols-2">
                {m.ablation.with_reviewer && (
                  <div className="rounded-lg border border-emerald-500/30 bg-emerald-950/20 p-4 text-sm">
                    <p className="font-semibold text-emerald-300">Reviewer Enabled</p>
                    <p className="mt-1 text-slate-300">
                      Runs: {m.ablation.with_reviewer.total_runs} • Resolve: {m.ablation.with_reviewer.resolve_rate_pct}% •
                      Wasted test cycles blocked: <strong>{m.ablation.with_reviewer.total_reviewer_rejections}</strong>
                    </p>
                  </div>
                )}
                {m.ablation.without_reviewer && (
                  <div className="rounded-lg border border-slate-600/50 bg-panel/40 p-4 text-sm">
                    <p className="font-semibold text-slate-200">Reviewer Disabled</p>
                    <p className="mt-1 text-slate-300">
                      Runs: {m.ablation.without_reviewer.total_runs} • Resolve: {m.ablation.without_reviewer.resolve_rate_pct}% •
                      Reviewer rejections: <strong>0</strong>
                    </p>
                  </div>
                )}
              </div>
            </div>
          )}

          {m.failed_cases.length > 0 && (
            <div className="card border-rose-500/40">
              <h2 className="mb-3 text-base font-semibold text-rose-300">
                Failed-Run Diagnosis ({m.failed_cases.length} failed execution(s))
              </h2>
              <div className="space-y-3">
                {m.failed_cases.slice(0, 3).map((fc, idx) => (
                  <div key={idx} className="rounded-lg border border-rose-500/30 bg-rose-950/20 p-3 text-xs text-slate-200">
                    <div className="mb-1 flex items-center gap-2 font-mono text-rose-300">
                      <span>{fc.bug_category}</span>
                      <span>run #{fc.run_number}</span>
                      <span>attempts={fc.patch_attempts}/6</span>
                      <span>reverts={fc.reverted_patches}</span>
                      <span>reviewer_rejected={fc.reviewer_rejections}</span>
                    </div>
                    <p>{fc.failure_diagnosis}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="card">
            <h2 className="mb-3 text-base font-semibold text-white">All Individual Execution Records</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-borderline uppercase text-slate-400">
                  <tr>
                    <th className="py-2 pr-3">Bug</th>
                    <th className="py-2 pr-3">Run</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Edits</th>
                    <th className="py-2 pr-3">Reverts</th>
                    <th className="py-2 pr-3">Rev Rej</th>
                    <th className="py-2 pr-3">Diff Lines</th>
                    <th className="py-2 pr-3">Time (s)</th>
                    <th className="py-2">Provider</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-borderline/50">
                  {resultsQ.data?.map((r) => (
                    <tr key={r.id}>
                      <td className="py-2 pr-3 font-mono text-sky-300">{r.bug_category}</td>
                      <td className="py-2 pr-3">#{r.run_number}</td>
                      <td className="py-2 pr-3">
                        <StatusBadge value={r.resolved ? "resolved" : "failed"} />
                      </td>
                      <td className="py-2 pr-3">{r.patch_attempts}</td>
                      <td className="py-2 pr-3">{r.reverted_patches}</td>
                      <td className="py-2 pr-3">{r.reviewer_rejections}</td>
                      <td className="py-2 pr-3">{r.changed_lines}</td>
                      <td className="py-2 pr-3">{r.total_duration_seconds.toFixed(2)}</td>
                      <td className="py-2 font-mono text-slate-400">{r.provider_mode}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
