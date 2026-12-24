import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ScrollText } from "lucide-react";
import { apiRequest } from "../services/api";
import { ErrorState, LoadingState, StatusBadge } from "../components/StatusBadge";

interface TraceFileSummary {
  filename: string;
  run_id?: string;
  task_description?: string;
  status?: string;
  resolved?: boolean;
  provider_mode?: string;
  patch_attempts_count?: number;
  reverts_count?: number;
  reviewer_rejections_count?: number;
  event_count: number;
  size_bytes: number;
}

export const TracesPage: React.FC = () => {
  const listQ = useQuery({
    queryKey: ["trace-files"],
    queryFn: () => apiRequest<TraceFileSummary[]>("/traces/files"),
  });
  const [selected, setSelected] = useState("");
  const activeFile = selected || listQ.data?.[0]?.filename || "";

  const docQ = useQuery({
    queryKey: ["trace-file-doc", activeFile],
    queryFn: () => apiRequest<Record<string, unknown>>(`/traces/files/${encodeURIComponent(activeFile)}`),
    enabled: Boolean(activeFile),
  });

  if (listQ.isLoading) return <LoadingState label="Loading JSON execution traces..." />;
  if (listQ.error) return <ErrorState message={listQ.error.message} />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-white">Structured Execution Traces</h1>
        <p className="text-sm text-slate-400">
          Inspect real JSON audit logs persisted under <code className="text-sky-300">traces/</code>.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="card space-y-2 lg:col-span-4">
          <p className="mb-2 text-xs font-semibold uppercase text-slate-400">Trace Artifacts</p>
          {listQ.data?.length === 0 ? (
            <p className="text-sm text-slate-400">No trace files saved yet.</p>
          ) : (
            listQ.data?.map((tf) => (
              <button
                key={tf.filename}
                onClick={() => setSelected(tf.filename)}
                className={`w-full rounded-lg border p-3 text-left transition ${
                  activeFile === tf.filename
                    ? "border-sky-500/60 bg-sky-500/10"
                    : "border-borderline bg-panel/40 hover:border-slate-600"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="flex min-w-0 items-center gap-1.5 font-mono text-xs text-white">
                    <ScrollText className="h-3.5 w-3.5 shrink-0 text-sky-400" />
                    <span className="truncate">{tf.filename}</span>
                  </span>
                  {tf.status && <StatusBadge value={tf.status} />}
                </div>
                <p className="mt-1 text-[11px] text-slate-400">
                  {tf.event_count} events • {(tf.size_bytes / 1024).toFixed(1)} KB
                </p>
              </button>
            ))
          )}
        </div>

        <div className="card lg:col-span-8">
          <h2 className="mb-3 font-mono text-xs text-sky-300">{activeFile || "Select a trace file"}</h2>
          {docQ.isLoading ? (
            <LoadingState label="Reading JSON..." />
          ) : (
            <pre className="max-h-[600px] overflow-auto rounded-lg border border-borderline bg-canvas p-4 font-mono text-xs text-slate-200">
              {docQ.data ? JSON.stringify(docQ.data, null, 2) : "No trace selected."}
            </pre>
          )}
        </div>
      </div>
    </div>
  );
};
