import { useAuthStore } from "./store/authStore";
import { lazy, Suspense } from "react";
import { PageSkeleton } from "./components/ui/PageSkeleton";




import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AppLayout } from "./components/layout/AppLayout";
import { AdminLayout } from "./components/layout/AdminLayout";









import "./index.css";





const Research = lazy(()=>import("./pages/Research"));
const PlanComparisonPage = lazy(() => import("./simulation/PlanComparison").then(m => ({ default: m.PlanComparisonPage })));
const SimulationPage = lazy(() => import("./pages/SimulationPage").then(m => ({ default: m.SimulationPage })));
const DirectionTrialPage = lazy(() => import("./pages/DirectionTrialPage").then(m => ({ default: m.DirectionTrialPage })));
const BrowserPage = lazy(() => import("./pages/BrowserPage").then(m => ({ default: m.BrowserPage })));
const LoginPage = lazy(() => import("./pages/LoginPage").then(m => ({ default: m.LoginPage })));
const HomePage = lazy(() => import("./pages/HomePage").then(m => ({ default: m.HomePage })));
const ResultPage = lazy(() => import("./pages/ResultPage").then(m => ({ default: m.ResultPage })));
const ConversationPage = lazy(() => import("./pages/ConversationPage").then(m => ({ default: m.ConversationPage })));
const HistoryPage = lazy(() => import("./pages/HistoryPage").then(m => ({ default: m.HistoryPage })));
const AdminDashboard = lazy(() => import("./pages/admin/AdminDashboard").then(m => ({ default: m.AdminDashboard })));
const AdminUsers = lazy(() => import("./pages/admin/AdminUsers").then(m => ({ default: m.AdminUsers })));
const AdminModels = lazy(() => import("./pages/admin/AdminModels").then(m => ({ default: m.AdminModels })));
const AdminLogs = lazy(() => import("./pages/admin/AdminLogs").then(m => ({ default: m.AdminLogs })));
const ProjectsPage = lazy(() => import("./pages/ProjectsPage").then(m => ({ default: m.ProjectsPage })));
const ProjectPage = lazy(() => import("./pages/ProjectPage").then(m => ({ default: m.ProjectPage })));
const SettingsPage = lazy(() => import("./pages/SettingsPage").then(m => ({ default: m.SettingsPage })));
const GitHubCompletePage = lazy(() => import("./pages/GitHubCompletePage").then(m => ({ default: m.GitHubCompletePage })));

const queryClient = new QueryClient({defaultOptions: {queries: {staleTime: 30_000, retry: 1}}});

useAuthStore.subscribe((state, previous) => {
  if (state.token !== previous.token) queryClient.clear();
});

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Suspense fallback={<PageSkeleton />}><Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/auth/github/complete" element={<GitHubCompletePage />} />

          <Route element={<AppLayout />}>
            <Route path="/" element={<HomePage />} />
            <Route path="/result/:id" element={<ResultPage />} />
            <Route path="/conversation/:id" element={<ConversationPage />} />
            <Route path="/history" element={<HistoryPage />} />
            <Route path="/research" element={<Research />} />
            <Route path="/simulation" element={<SimulationPage />} />
            <Route path="/simulation/plans/:source" element={<PlanComparisonPage />} />
            <Route path="/simulation/vision" element={<DirectionTrialPage visual />} />
            <Route path="/simulation/directions" element={<DirectionTrialPage />} />
            <Route path="/browser" element={<BrowserPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/projects" element={<ProjectsPage />} />
            <Route path="/projects/:id" element={<ProjectPage />} />
          </Route>

          <Route path="/admin" element={<AdminLayout />}>
            <Route index element={<AdminDashboard />} />
            <Route path="users" element={<AdminUsers />} />
            <Route path="models" element={<AdminModels />} />
            <Route path="logs" element={<AdminLogs />} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes></Suspense>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

