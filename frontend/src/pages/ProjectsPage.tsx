import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FolderGit2, Plus } from "lucide-react";
import { apiRequest } from "../services/api";
import type { BugTask, Project } from "../types";
import { ErrorState, LoadingState, StatusBadge } from "../components/StatusBadge";

export const ProjectsPage: React.FC = () => {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [repoName, setRepoName] = useState("sample-python-repository");
  const [selectedProjectId, setSelectedProjectId] = useState<string>("");

  const projectsQ = useQuery({
    queryKey: ["projects"],
    queryFn: () => apiRequest<Project[]>("/projects"),
  });
  const reposQ = useQuery({
    queryKey: ["available-repos"],
    queryFn: () => apiRequest<string[]>("/projects/available-repos"),
  });

  const activeId = selectedProjectId || projectsQ.data?.[0]?.id || "";
  const bugsQ = useQuery({
    queryKey: ["project-bugs", activeId],
    queryFn: () => apiRequest<BugTask[]>(`/projects/${activeId}/bugs`),
    enabled: Boolean(activeId),
  });

  const createMut = useMutation({
    mutationFn: () =>
      apiRequest<Project>("/projects", {
        method: "POST",
        body: JSON.stringify({ name, description, repo_name: repoName, language: "python" }),
      }),
    onSuccess: (p) => {
      setName("");
      setDescription("");
      setSelectedProjectId(p.id);
      qc.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  if (projectsQ.isLoading) return <LoadingState label="Loading projects..." />;
  if (projectsQ.error) return <ErrorState message={projectsQ.error.message} />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-white">Projects</h1>
        <p className="text-sm text-slate-400">
          Manage repositories registered inside the confined workspace root.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="card lg:col-span-2 space-y-3">
          <h2 className="text-base font-semibold text-white">Registered Projects</h2>
          {projectsQ.data?.length === 0 ? (
            <p className="py-6 text-sm text-slate-400">No projects registered yet.</p>
          ) : (
            <div className="space-y-2">
              {projectsQ.data?.map((proj) => (
                <button
                  key={proj.id}
                  onClick={() => setSelectedProjectId(proj.id)}
                  className={`w-full rounded-xl border p-4 text-left transition ${
                    activeId === proj.id
                      ? "border-sky-500/60 bg-sky-500/10"
                      : "border-borderline bg-panel/40 hover:border-slate-600"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <FolderGit2 className="h-4 w-4 text-sky-400" />
                      <span className="font-medium text-white">{proj.name}</span>
                    </div>
                    <span className="rounded bg-canvas px-2 py-0.5 font-mono text-[11px] text-slate-400">
                      {proj.repo_name}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-400">{proj.description || "No description"}</p>
                </button>
              ))}
            </div>
          )}
        </div>

        <form
          className="card space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            createMut.mutate();
          }}
        >
          <h2 className="flex items-center gap-2 text-base font-semibold text-white">
            <Plus className="h-4 w-4 text-sky-400" /> Register Project
          </h2>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Project Name</label>
            <input
              required
              minLength={2}
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="input"
              placeholder="Billing Service Fork"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Repository (workspace/)</label>
            <select value={repoName} onChange={(e) => setRepoName(e.target.value)} className="input">
              {(reposQ.data || ["sample-python-repository"]).map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Description</label>
            <textarea
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="input"
              placeholder="Python billing service with pytest suite"
            />
          </div>
          {createMut.error && (
            <p className="text-xs text-rose-300">{(createMut.error as Error).message}</p>
          )}
          <button type="submit" disabled={createMut.isPending} className="btn-primary w-full">
            {createMut.isPending ? "Creating..." : "Create Project"}
          </button>
        </form>
      </div>

      {activeId && (
        <div className="card">
          <h2 className="mb-3 text-base font-semibold text-white">Seeded Bug Tasks in Selected Project</h2>
          {bugsQ.isLoading ? (
            <LoadingState label="Loading bug tasks..." />
          ) : (bugsQ.data?.length || 0) === 0 ? (
            <p className="text-sm text-slate-400">No seeded bug tasks linked to this project.</p>
          ) : (
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {bugsQ.data?.map((bug) => (
                <div key={bug.id} className="rounded-lg border border-borderline bg-panel/40 p-4">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs text-sky-400">{bug.category}</span>
                    <StatusBadge value={bug.difficulty === "Low" ? "LOW" : bug.difficulty === "High" ? "HIGH" : "MEDIUM"} />
                  </div>
                  <p className="mt-1.5 text-sm font-medium text-white">{bug.title}</p>
                  <p className="mt-1 text-xs text-slate-400">{bug.description}</p>
                  <p className="mt-2 font-mono text-[11px] text-slate-500">Test: {bug.target_test}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
