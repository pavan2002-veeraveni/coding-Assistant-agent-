import React from "react";
import { useQuery } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { apiRequest } from "../services/api";
import type { SandboxExecution } from "../types";
import { ErrorState, LoadingState, StatusBadge } from "../components/StatusBadge";

interface SandboxStatus {
  docker_available: boolean;
  docker_info: string;
  sandbox_image: string;
  image_present: boolean;
  config: Record<string, string | number | boolean>;
  security_policy: { flag: string; value: string; threat_prevented: string; rationale: string }[];
}

export const SandboxPage: React.FC = () => {
  const statusQ = useQuery({ queryKey: ["sandbox-status"], queryFn: () => apiRequest<SandboxStatus>("/sandbox/status") });
  const execQ = useQuery({
    queryKey: ["sandbox-executions"],
    queryFn: () => apiRequest<SandboxExecution[]>("/sandbox/executions?limit=40"),
  });

  if (statusQ.isLoading) return <LoadingState label="Inspecting Docker sandbox..." />;
  if (statusQ.error || !statusQ.data) return <ErrorState message={statusQ.error?.message || "Failed to load sandbox status."} />;

  const s = statusQ.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Sandbox Monitoring & Security Policy</h1>
          <p className="text-sm text-slate-400">
            Ephemeral, network-disabled, non-root Docker execution containment controls.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge value={s.docker_available ? "ok" : "error"} />
          <span className="font-mono text-xs text-slate-300">
            {s.docker_available ? `Docker ${s.docker_info}` : "Docker Unavailable"}
          </span>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <div className="card p-4">
          <p className="text-[11px] text-slate-400">Image</p>
          <p className="mt-1 truncate font-mono text-xs text-sky-300">{s.sandbox_image}</p>
        </div>
        <div className="card p-4">
          <p className="text-[11px] text-slate-400">Network Mode</p>
          <p className="mt-1 font-mono text-sm font-semibold text-emerald-400">{String(s.config.network_mode)}</p>
        </div>
        <div className="card p-4">
          <p className="text-[11px] text-slate-400">Resource Caps</p>
          <p className="mt-1 font-mono text-xs text-white">
            {String(s.config.cpu_limit)} CPU / {String(s.config.memory_limit)} / {String(s.config.pids_limit)} PIDs
          </p>
        </div>
        <div className="card p-4">
          <p className="text-[11px] text-slate-400">Execution User</p>
          <p className="mt-1 font-mono text-sm text-white">{String(s.config.non_root_user)}</p>
        </div>
      </div>

      <div className="card">
        <h2 className="mb-3 flex items-center gap-2 text-base font-semibold text-white">
          <ShieldCheck className="h-4 w-4 text-emerald-400" /> Restriction → Threat Prevented Matrix
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-borderline uppercase text-slate-400">
              <tr>
                <th className="py-2 pr-4">Restriction</th>
                <th className="py-2 pr-4">Value</th>
                <th className="py-2 pr-4">Threat Prevented</th>
                <th className="py-2">Rationale</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-borderline/60">
              {s.security_policy.map((row) => (
                <tr key={row.flag}>
                  <td className="py-2.5 pr-4 font-mono text-sky-300">{row.flag}</td>
                  <td className="py-2.5 pr-4 font-mono text-slate-200">{row.value}</td>
                  <td className="py-2.5 pr-4 font-medium text-emerald-300">{row.threat_prevented}</td>
                  <td className="py-2.5 text-slate-400">{row.rationale}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card">
        <h2 className="mb-3 text-base font-semibold text-white">Container Execution History</h2>
        {(execQ.data?.length || 0) === 0 ? (
          <p className="py-6 text-center text-sm text-slate-400">
            No sandbox container executions recorded yet.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-borderline uppercase text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Command</th>
                  <th className="py-2 pr-3">Net</th>
                  <th className="py-2 pr-3">User</th>
                  <th className="py-2 pr-3">Exit</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2">Duration</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-borderline/50">
                {execQ.data?.map((e) => (
                  <tr key={e.id}>
                    <td className="py-2 pr-3 font-mono text-slate-200">{e.command}</td>
                    <td className="py-2 pr-3 font-mono text-emerald-300">{e.network_mode}</td>
                    <td className="py-2 pr-3 font-mono text-slate-400">{e.non_root_user}</td>
                    <td className="py-2 pr-3">{e.exit_code ?? "-"}</td>
                    <td className="py-2 pr-3"><StatusBadge value={e.status} /></td>
                    <td className="py-2">{e.duration_seconds.toFixed(2)}s</td>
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
