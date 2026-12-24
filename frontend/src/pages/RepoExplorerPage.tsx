import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import Editor from "@monaco-editor/react";
import { FileCode2, Lock, Search } from "lucide-react";
import { apiRequest } from "../services/api";
import type { Project, RepoFile } from "../types";
import { ErrorState, LoadingState } from "../components/StatusBadge";

export const RepoExplorerPage: React.FC = () => {
  const projectsQ = useQuery({
    queryKey: ["projects"],
    queryFn: () => apiRequest<Project[]>("/projects"),
  });
  const [projectId, setProjectId] = useState("");
  const activeProjectId = projectId || projectsQ.data?.[0]?.id || "";
  const [selectedPath, setSelectedPath] = useState("src/billing/invoice.py");
  const [searchPattern, setSearchPattern] = useState("");
  const [lineJump, setLineJump] = useState<number>(1);
  const [editorRef, setEditorRef] = useState<any>(null);

  const filesQ = useQuery({
    queryKey: ["repo-files", activeProjectId],
    queryFn: () => apiRequest<RepoFile[]>(`/repositories/${activeProjectId}/files`),
    enabled: Boolean(activeProjectId),
  });

  const fileQ = useQuery({
    queryKey: ["repo-read", activeProjectId, selectedPath],
    queryFn: () =>
      apiRequest<{ path: string; content: string; total_lines: number; is_protected_test: boolean }>(
        `/repositories/${activeProjectId}/read?path=${encodeURIComponent(selectedPath)}&start=1&end=500`
      ),
    enabled: Boolean(activeProjectId && selectedPath),
  });

  const searchMut = useMutation({
    mutationFn: () =>
      apiRequest<{ result: string; status: string; metadata?: { hit_count?: number } }>(
        `/repositories/${activeProjectId}/search`,
        { method: "POST", body: JSON.stringify({ pattern: searchPattern, glob: "**/*.py", max_hits: 40 }) }
      ),
  });

  const jumpToLine = (line: number) => {
    setLineJump(line);
    if (editorRef) {
      editorRef.revealLineInCenter(line);
      editorRef.setPosition({ lineNumber: line, column: 1 });
      editorRef.focus();
    }
  };

  if (projectsQ.isLoading) return <LoadingState label="Loading repositories..." />;
  if (projectsQ.error) return <ErrorState message={projectsQ.error.message} />;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-white">Repository Explorer</h1>
          <p className="text-sm text-slate-400">
            Path-scoped read-only file tree, regex search, and Monaco syntax viewer.
          </p>
        </div>
        <select
          value={activeProjectId}
          onChange={(e) => setProjectId(e.target.value)}
          className="input w-auto min-w-[240px]"
        >
          {projectsQ.data?.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} ({p.repo_name})
            </option>
          ))}
        </select>
      </div>

      <div className="grid gap-4 lg:grid-cols-12">
        <div className="card space-y-4 lg:col-span-4">
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (searchPattern.trim()) searchMut.mutate();
            }}
          >
            <input
              value={searchPattern}
              onChange={(e) => setSearchPattern(e.target.value)}
              className="input"
              placeholder="Regex grep (e.g. def slice_items)"
            />
            <button type="submit" className="btn-secondary px-3" disabled={searchMut.isPending}>
              <Search className="h-4 w-4" />
            </button>
          </form>

          {searchMut.data && (
            <div className="rounded-lg border border-borderline bg-canvas p-2.5">
              <p className="mb-1 text-[11px] font-semibold uppercase text-sky-400">
                Search Results ({searchMut.data.metadata?.hit_count ?? 0})
              </p>
              <pre className="max-h-36 overflow-auto font-mono text-[11px] text-slate-300">
                {searchMut.data.result}
              </pre>
            </div>
          )}

          {searchMut.error && (
            <p className="text-xs text-rose-300">{(searchMut.error as Error).message}</p>
          )}

          <div>
            <p className="mb-2 text-xs font-semibold uppercase text-slate-400">Repository Files</p>
            <div className="max-h-[430px] space-y-1 overflow-y-auto">
              {filesQ.data?.map((f) => (
                <button
                  key={f.path}
                  onClick={() => setSelectedPath(f.path)}
                  className={`flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-left text-xs transition ${
                    selectedPath === f.path
                      ? "bg-sky-500/15 text-sky-300"
                      : "text-slate-300 hover:bg-panel"
                  }`}
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <FileCode2 className="h-3.5 w-3.5 shrink-0 text-slate-500" />
                    <span className="truncate font-mono">{f.path}</span>
                  </span>
                  {f.is_protected_test && (
                    <span title="Protected test file (read-only)">
                      <Lock className="h-3 w-3 shrink-0 text-amber-400" />
                    </span>
                  )}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="card flex flex-col lg:col-span-8">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="font-mono text-xs text-sky-300">{selectedPath}</span>
              {fileQ.data?.is_protected_test && (
                <span className="inline-flex items-center gap-1 rounded bg-amber-500/15 px-2 py-0.5 text-[10px] font-medium text-amber-300">
                  <Lock className="h-2.5 w-2.5" /> PROTECTED TEST
                </span>
              )}
            </div>
            <div className="flex items-center gap-2">
              <span className="text-xs text-slate-400">Line:</span>
              <input
                type="number"
                min={1}
                value={lineJump}
                onChange={(e) => jumpToLine(Math.max(1, Number(e.target.value) || 1))}
                className="input w-20 py-1 text-xs"
              />
            </div>
          </div>

          <div className="min-h-[480px] overflow-hidden rounded-lg border border-borderline">
            <Editor
              height="480px"
              theme="vs-dark"
              language={selectedPath.endsWith(".py") ? "python" : selectedPath.endsWith(".toml") ? "ini" : "plaintext"}
              value={fileQ.data?.content || ""}
              onMount={(editor) => setEditorRef(editor)}
              options={{
                readOnly: true,
                minimap: { enabled: false },
                fontSize: 13,
                lineNumbers: "on",
                scrollBeyondLastLine: false,
              }}
            />
          </div>
        </div>
      </div>
    </div>
  );
};
