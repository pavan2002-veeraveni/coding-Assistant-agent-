import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ArrowRight, Bot, CheckCircle2, Clock, FolderGit2, Layers, XCircle } from "lucide-react";
import { apiRequest } from "../services/api";
import { ErrorState, LoadingState, StatusBadge } from "../components/StatusBadge";

interface DashboardData {
  total_projects: number;
  total_agent_executions: number;
  successful_executions: number;
  failed_executions: number;
  overall_resolution_rate_pct: number;
  average_patch_attempts: number;
  average_execution_duration_seconds: number;
  recent_activity: {
    id: string;
    task_description: string;
    status: string;
    provider_mode: string;
    patch_attempts_count: number;
    reverts_count: number;
    duration_seconds: number;
    created_at: string;
  }[];
}

export const DashboardPage: React.FC = () => {
  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard-analytics"],
    queryFn: () => apiRequest<DashboardData>("/analytics/dashboard"),
    refetchInterval: 10000,
  });

  if (isLoading) return <LoadingState label="Loading live dashboard metrics..." />;
  if (error || !data) return <ErrorState message={error instanceof Error ? error.message : "Failed to load dashboard."} />;

  const kpis = [
    { label: "Total Projects", value: data.total_projects, icon: FolderGit2, tone: "text-sky-400" },
    { label: "Total Executions", value: data.total_agent_executions, icon: Bot, tone: "text-indigo-400" },
    { label: "Successful", value: data.successful_executions, icon: CheckCircle2, tone: "text-emerald-400" },
    { label: "Failed", value: data.failed_executions, icon: XCircle, tone: "text-rose-400" },
    { label: "Resolution Rate", value: `${data.overall_resolution_rate_pct}%`, icon: Layers, tone: "text-sky-300" },
    { label: "Avg Patch Attempts", value: data.average_patch_attempts, icon: Layers, tone: "text-amber-300" },
    { label: "Avg Duration", value: `${data.average_execution_duration_seconds}s`, icon: Clock, tone: "text-slate-200" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Engineering Dashboard</h1>
          <p className="text-sm text-slate-400">
            Live metrics computed from PostgreSQL execution records and Docker-verified runs.
          </p>
        </div>
        <div className="flex gap-2">
          <Link to="/assistant" className="btn-primary">
            <Bot className="h-4 w-4" />
            Launch Agent
          </Link>
          <Link to="/benchmarks" className="btn-secondary">
            View Benchmarks
          </Link>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 xl:grid-cols-4">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <div key={kpi.label} className="card">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-400">{kpi.label}</span>
                <Icon className={`h-4 w-4 ${kpi.tone}`} />
              </div>
              <p className="mt-2 text-2xl font-semibold text-white">{kpi.value}</p>
            </div>
          );
        })}
      </div>

      <div className="card">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-base font-semibold text-white">Recent Agent Activity</h2>
          <Link to="/traces" className="text-xs text-sky-400 hover:underline">
            Browse JSON traces →
          </Link>
        </div>
        {data.recent_activity.length === 0 ? (
          <p className="py-6 text-center text-sm text-slate-400">
            No agent runs recorded yet. Launch a run from Coding Assistant or execute the Benchmark Suite.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-borderline text-xs uppercase text-slate-400">
                <tr>
                  <th className="py-2 pr-4">Task</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 pr-4">Provider</th>
                  <th className="py-2 pr-4">Attempts</th>
                  <th className="py-2 pr-4">Reverts</th>
                  <th className="py-2 pr-4">Duration</th>
                  <th className="py-2" />
                </tr>
              </thead>
              <tbody className="divide-y divide-borderline/60">
                {data.recent_activity.map((item) => (
                  <tr key={item.id} className="hover:bg-panel/40">
                    <td className="max-w-md truncate py-3 pr-4 text-slate-200">{item.task_description}</td>
                    <td className="py-3 pr-4">
                      <StatusBadge value={item.status} />
                    </td>
                    <td className="py-3 pr-4 font-mono text-xs text-slate-400">{item.provider_mode}</td>
                    <td className="py-3 pr-4 text-slate-300">{item.patch_attempts_count}</td>
                    <td className="py-3 pr-4 text-slate-300">{item.reverts_count}</td>
                    <td className="py-3 pr-4 text-slate-300">{item.duration_seconds.toFixed(2)}s</td>
                    <td className="py-3 text-right">
                      <Link
                        to={`/runs/${item.id}`}
                        className="inline-flex items-center gap-1 text-xs text-sky-400 hover:underline"
                      >
                        Inspect <ArrowRight className="h-3 w-3" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
