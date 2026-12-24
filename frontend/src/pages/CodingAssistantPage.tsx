import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { Bot, Cpu, Play, Shield, ShieldAlert, Sparkles } from "lucide-react";
import { apiRequest } from "../services/api";
import type { AgentRun, BugTask, Project } from "../types";
import { ErrorState, LoadingState, StatusBadge } from "../components/StatusBadge";

interface RuntimeSettings {
  llm_provider: string;
  llm_model: string;
  openai_key_set: boolean;
  gemini_key_set: boolean;
  anthropic_key_set: boolean;
  agent_max_patch_attempts: number;
  sandbox_image: string;
  sandbox_network_mode: string;
  sandbox_non_root_user: string;
}

const PROVIDER_MODELS: Record<string, string[]> = {
  gemini: ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.5-flash-lite", "gemini-flash-latest", "gemini-3-flash-preview"],
  openai: ["gpt-4o-mini", "gpt-4o"],
  anthropic: ["claude-3-5-sonnet-20241022"],
  local_heuristic: ["local-diagnostic-v1"],
};

const QUICK_TASKS = [
  { label: "Pagination Off-by-One", target: "tests/test_pagination.py", text: "Fix the failing pagination slice test in tests/test_pagination.py." },
  { label: "Discount Boundary", target: "tests/test_billing.py", text: "Fix the failing gold-tier discount rate boundary condition test." },
  { label: "Missing Null Check", target: "tests/test_billing.py", text: "Fix AttributeError when customer or customer.address is None." },
  { label: "Broken Import", target: "tests/test_reporting.py", text: "Resolve the ModuleNotFoundError in reporting.py." },
];

export const CodingAssistantPage: React.FC = () => {
  const navigate = useNavigate();
  const qc = useQueryClient();

  const projectsQ = useQuery({ queryKey: ["projects"], queryFn: () => apiRequest<Project[]>("/projects") });
  const settingsQ = useQuery({ queryKey: ["runtime-settings"], queryFn: () => apiRequest<RuntimeSettings>("/settings/runtime") });

  const [projectId, setProjectId] = useState("");
  const activeProjectId = projectId || projectsQ.data?.[0]?.id || "";

  const bugsQ = useQuery({
    queryKey: ["project-bugs", activeProjectId],
    queryFn: () => apiRequest<BugTask[]>(`/projects/${activeProjectId}/bugs`),
    enabled: Boolean(activeProjectId),
  });

  const runsQ = useQuery({
    queryKey: ["agent-runs"],
    queryFn: () => apiRequest<AgentRun[]>("/agents?limit=15"),
    refetchInterval: 5000,
  });

  const [bugTaskId, setBugTaskId] = useState("");
  const [taskDescription, setTaskDescription] = useState("Make the failing test in tests/test_pagination.py pass.");
  const [targetTest, setTargetTest] = useState("tests/test_pagination.py");
  const [reviewerEnabled, setReviewerEnabled] = useState(true);
  const [maxAttempts, setMaxAttempts] = useState(6);
  const [provider, setProvider] = useState("local_heuristic");
  const [modelName, setModelName] = useState("local-diagnostic-v1");

  useEffect(() => {
    if (settingsQ.data) {
      setProvider(settingsQ.data.llm_provider);
      setModelName(settingsQ.data.llm_model);
    }
  }, [settingsQ.data]);

  const keyConfigured = (p: string): boolean => {
    if (p === "local_heuristic") return true;
    if (!settingsQ.data) return false;
    if (p === "gemini") return settingsQ.data.gemini_key_set;
    if (p === "openai") return settingsQ.data.openai_key_set;
    if (p === "anthropic") return settingsQ.data.anthropic_key_set;
    return false;
  };

  const handleProviderChange = (next: string) => {
    setProvider(next);
    setModelName(PROVIDER_MODELS[next]?.[0] || "");
  };

  const launchMut = useMutation({
    mutationFn: () =>
      apiRequest<AgentRun>("/agents/run", {
        method: "POST",
        body: JSON.stringify({
          project_id: activeProjectId,
          bug_task_id: bugTaskId || null,
          task_description: taskDescription,
          target_test: targetTest,
          reviewer_enabled: reviewerEnabled,
          max_attempts: maxAttempts,
          provider_override: provider,
          model_override: modelName,
        }),
      }),
    onSuccess: (run) => {
      qc.invalidateQueries({ queryKey: ["agent-runs"] });
      navigate(`/runs/${run.id}`);
    },
  });

  const onSelectBug = (id: string) => {
    setBugTaskId(id);
    const found = bugsQ.data?.find((b) => b.id === id);
    if (found) {
      setTargetTest(found.target_test);
      setTaskDescription(`Fix seeded bug [${found.category}]: ${found.title}. ${found.description}`);
    }
  };

  if (projectsQ.isLoading) return <LoadingState />;
  if (projectsQ.error) return <ErrorState message={projectsQ.error.message} />;

  const selectedKeyReady = keyConfigured(provider);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Autonomous Coding Assistant</h1>
          <p className="text-sm text-slate-400">
            Repository-aware LLM tool-calling agent with path-scoped tools, reviewer gate, and isolated Docker verification.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-borderline bg-surface px-3.5 py-2 text-xs">
          <Cpu className="h-4 w-4 text-sky-400" />
          <span className="text-slate-400">Active Engine:</span>
          <span className="font-mono font-semibold text-sky-300">{provider}</span>
          <span className="text-slate-500">/</span>
          <span className="font-mono text-slate-200">{modelName}</span>
          <StatusBadge value={selectedKeyReady ? "ok" : "error"} />
        </div>
      </div>

      {!selectedKeyReady && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-500/40 bg-amber-950/25 px-4 py-3 text-xs text-amber-200">
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 shrink-0 text-amber-400" />
            <span>
              API key for <strong className="font-mono">{provider}</strong> is not configured in <code className="font-mono">.env</code>.
              Add it and restart the backend, or switch to <code className="font-mono">local_heuristic</code> for offline runs.
            </span>
          </div>
          <Link to="/settings" className="text-amber-300 underline">
            Setup Guide →
          </Link>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <form
          className="card space-y-4 lg:col-span-5"
          onSubmit={(e) => {
            e.preventDefault();
            launchMut.mutate();
          }}
        >
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <Bot className="h-4 w-4 text-sky-400" /> Agent & LLM Configuration
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs text-slate-400">LLM Provider</label>
              <select value={provider} onChange={(e) => handleProviderChange(e.target.value)} className="input font-mono text-xs">
                <option value="gemini">
                  gemini {settingsQ.data?.gemini_key_set ? "(Key Ready)" : "(No Key)"}
                </option>
                <option value="openai">
                  openai {settingsQ.data?.openai_key_set ? "(Key Ready)" : "(No Key)"}
                </option>
                <option value="anthropic">
                  anthropic {settingsQ.data?.anthropic_key_set ? "(Key Ready)" : "(No Key)"}
                </option>
                <option value="local_heuristic">local_heuristic (Offline)</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Model</label>
              <select value={modelName} onChange={(e) => setModelName(e.target.value)} className="input font-mono text-xs">
                {(PROVIDER_MODELS[provider] || [modelName]).map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs text-slate-400">Project Repository</label>
            <select value={activeProjectId} onChange={(e) => setProjectId(e.target.value)} className="input">
              {projectsQ.data?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.repo_name})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1 block text-xs text-slate-400">Optional Seeded Bug Preset</label>
            <select value={bugTaskId} onChange={(e) => onSelectBug(e.target.value)} className="input">
              <option value="">Clean repository (no seeded bug injected)</option>
              {bugsQ.data?.map((b) => (
                <option key={b.id} value={b.id}>
                  [{b.category}] {b.title} ({b.difficulty})
                </option>
              ))}
            </select>
          </div>

          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <label className="text-xs text-slate-400">Task Prompt</label>
              <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
                <Sparkles className="h-3 w-3" /> Quick presets
              </span>
            </div>
            <div className="mb-2 flex flex-wrap gap-1.5">
              {QUICK_TASKS.map((qt) => (
                <button
                  key={qt.label}
                  type="button"
                  onClick={() => {
                    setTaskDescription(qt.text);
                    setTargetTest(qt.target);
                  }}
                  className="rounded-md border border-borderline bg-panel px-2 py-0.5 text-[11px] text-slate-300 transition hover:border-sky-500/50 hover:text-white"
                >
                  {qt.label}
                </button>
              ))}
            </div>
            <textarea
              rows={3}
              required
              minLength={5}
              value={taskDescription}
              onChange={(e) => setTaskDescription(e.target.value)}
              className="input"
              placeholder="Describe the failing test or bug to diagnose and fix..."
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs text-slate-400">Target Test</label>
              <input
                value={targetTest}
                onChange={(e) => setTargetTest(e.target.value)}
                className="input font-mono text-xs"
                placeholder="tests/test_billing.py"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Max Patch Attempts (1–6)</label>
              <input
                type="number"
                min={1}
                max={6}
                value={maxAttempts}
                onChange={(e) => setMaxAttempts(Math.min(6, Math.max(1, Number(e.target.value))))}
                className="input"
              />
            </div>
          </div>

          <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-borderline bg-panel/50 px-3 py-2.5 text-xs text-slate-200">
            <input
              type="checkbox"
              checked={reviewerEnabled}
              onChange={(e) => setReviewerEnabled(e.target.checked)}
              className="rounded border-slate-600 bg-canvas"
            />
            <Shield className="h-4 w-4 text-sky-400" />
            Enable Independent Reviewer Agent gate (blocks unsafe/broad diffs before Docker)
          </label>

          {launchMut.error && (
            <p className="rounded-lg border border-rose-500/40 bg-rose-950/30 px-3 py-2 text-xs text-rose-200">
              {(launchMut.error as Error).message}
            </p>
          )}

          <button
            type="submit"
            disabled={launchMut.isPending || !activeProjectId || !selectedKeyReady}
            className="btn-primary w-full"
          >
            <Play className="h-4 w-4" />
            {launchMut.isPending ? "Starting sandbox run..." : `Run with ${provider} (${modelName})`}
          </button>
        </form>

        <div className="card lg:col-span-7">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold text-white">Recent Agent Executions</h2>
            <span className="text-xs text-slate-400">{runsQ.data?.length || 0} shown</span>
          </div>
          {(runsQ.data?.length || 0) === 0 ? (
            <p className="py-8 text-center text-sm text-slate-400">No executions yet.</p>
          ) : (
            <div className="space-y-2.5">
              {runsQ.data?.map((r) => (
                <Link
                  key={r.id}
                  to={`/runs/${r.id}`}
                  className="block rounded-lg border border-borderline bg-panel/40 p-3.5 transition hover:border-sky-500/50"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="max-w-md truncate text-sm font-medium text-white">
                      {r.task_description}
                    </span>
                    <StatusBadge value={r.status} />
                  </div>
                  <div className="mt-2 flex flex-wrap gap-3 text-xs text-slate-400">
                    <span className="font-mono text-sky-300">{r.provider_mode}/{r.model_name}</span>
                    <span>Attempts: {r.patch_attempts_count}/{r.max_attempts}</span>
                    <span>Reverts: {r.reverts_count}</span>
                    <span>Rejected: {r.reviewer_rejections_count}</span>
                    <span>{r.duration_seconds.toFixed(2)}s</span>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
