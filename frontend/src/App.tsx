import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { AppLayout } from "./layouts/AppLayout";
import { LoginPage } from "./pages/LoginPage";
import { DashboardPage } from "./pages/DashboardPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { RepoExplorerPage } from "./pages/RepoExplorerPage";
import { CodingAssistantPage } from "./pages/CodingAssistantPage";
import { LiveRunPage } from "./pages/LiveRunPage";
import { DiffViewerPage } from "./pages/DiffViewerPage";
import { TestResultsPage } from "./pages/TestResultsPage";
import { BenchmarksPage } from "./pages/BenchmarksPage";
import { TracesPage } from "./pages/TracesPage";
import { SandboxPage } from "./pages/SandboxPage";
import { SettingsPage } from "./pages/SettingsPage";
import { LoadingState } from "./components/StatusBadge";

const ProtectedRoutes: React.FC = () => {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-canvas">
        <LoadingState label="Initializing session..." />
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <AppLayout />;
};

export const App: React.FC = () => (
  <AuthProvider>
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route element={<ProtectedRoutes />}>
          <Route index element={<DashboardPage />} />
          <Route path="/projects" element={<ProjectsPage />} />
          <Route path="/repositories" element={<RepoExplorerPage />} />
          <Route path="/assistant" element={<CodingAssistantPage />} />
          <Route path="/runs/:runId" element={<LiveRunPage />} />
          <Route path="/diffs" element={<DiffViewerPage />} />
          <Route path="/tests" element={<TestResultsPage />} />
          <Route path="/benchmarks" element={<BenchmarksPage />} />
          <Route path="/traces" element={<TracesPage />} />
          <Route path="/sandbox" element={<SandboxPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  </AuthProvider>
);

export default App;
