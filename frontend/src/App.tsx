import { lazy, Suspense, type ReactNode } from "react";
import { Outlet, Route, Routes, useMatch, useNavigate } from "react-router-dom";

import { AppShell } from "./components/AppShell";
import { RequireAuth } from "./components/auth/RequireAuth";
import { PageSkeleton } from "./components/PageSkeleton";
import { RouteErrorBoundary } from "./components/ErrorBoundary";
import { StudyStreakCard } from "./components/home/HomeCards";
import { useAccountProfile } from "./hooks/useAccountProfile";
import { useAppConfig } from "./hooks/useAppConfig";
import { useAuth } from "./hooks/useAuth";
import { LegalLinks } from "./components/PublicLayout";
import { ComplaintsPage } from "./pages/legal/ComplaintsPage";
import { PrivacyPage } from "./pages/legal/PrivacyPage";
import { TermsPage } from "./pages/legal/TermsPage";
import { LandingPage } from "./pages/LandingPage";
import { LoginPage } from "./pages/LoginPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { RecoverPage } from "./pages/RecoverPage";
import { ResetPasswordPage } from "./pages/ResetPasswordPage";
import { SignupPage } from "./pages/SignupPage";

const AccountPage = lazy(() => import("./pages/AccountPage").then((module) => ({ default: module.AccountPage })));
const DocumentsPage = lazy(() => import("./pages/DocumentsPage").then((module) => ({ default: module.DocumentsPage })));
const GoalsPage = lazy(() => import("./pages/GoalsPage").then((module) => ({ default: module.GoalsPage })));
const HomePage = lazy(() => import("./pages/HomePage").then((module) => ({ default: module.HomePage })));
const PlanDetailPage = lazy(() => import("./pages/PlanDetailPage").then((module) => ({ default: module.PlanDetailPage })));
const PlanPage = lazy(() => import("./pages/PlanPage").then((module) => ({ default: module.PlanPage })));
const SettingsPage = lazy(() => import("./pages/SettingsPage").then((module) => ({ default: module.SettingsPage })));
const TopicsPage = lazy(() => import("./pages/TopicsPage").then((module) => ({ default: module.TopicsPage })));
const DashboardPage = lazy(() => import("./pages/DashboardPage").then((module) => ({ default: module.DashboardPage })));
const DemoPage = lazy(() => import("./pages/DemoPage").then((module) => ({ default: module.DemoPage })));
const QuestionsPage = lazy(() => import("./pages/QuestionsPage").then((module) => ({ default: module.QuestionsPage })));
const PracticePage = lazy(() => import("./pages/PracticePage").then((module) => ({ default: module.PracticePage })));
const SessionPage = lazy(() => import("./pages/SessionPage").then((module) => ({ default: module.SessionPage })));
const AdminPage = lazy(() => import("./pages/AdminPage").then((module) => ({ default: module.AdminPage })));

function Lazy({ children }: { children: ReactNode }) {
  return <Suspense fallback={<PageSkeleton />}>{children}</Suspense>;
}

function SaasOnly({ children }: { children: ReactNode }) {
  const { isSaas, isPending } = useAppConfig();
  if (isPending) return <PageSkeleton />;
  return isSaas ? <>{children}</> : <NotFoundPage />;
}

function RequireAdmin({ children }: { children: ReactNode }) {
  const { isPending: configPending } = useAppConfig();
  const { loading: authLoading } = useAuth();
  const { enabled, isLoading: profileLoading, isAdmin } = useAccountProfile();

  if (configPending || authLoading || (enabled && profileLoading)) {
    return <PageSkeleton />;
  }
  return isAdmin ? <>{children}</> : <NotFoundPage />;
}

function AppLayout() {
  const focus = useMatch("/session/:sessionId") !== null;
  const { isSaas, hasLogin } = useAppConfig();
  const { session, signOut } = useAuth();
  const { isAdmin } = useAccountProfile();
  const navigate = useNavigate();
  return (
    <AppShell
      onSignOut={hasLogin && session ? () => void signOut().then(() => navigate("/login", { replace: true })) : undefined}
      chrome={focus ? "focus" : "default"}
      sidebarFooter={focus ? undefined : <StudyStreakCard />}
      showAccount={isSaas}
      footer={isSaas ? <LegalLinks /> : undefined}
      showAdmin={isAdmin}
    >
      <RouteErrorBoundary>
        <Lazy>
          <Outlet />
        </Lazy>
      </RouteErrorBoundary>
    </AppShell>
  );
}

export default function App() {
  return (
    <Routes>
      {/* Public landing without the app shell. */}
      <Route
        path="/"
        element={
          <RouteErrorBoundary>
            <LandingPage />
          </RouteErrorBoundary>
        }
      />
      <Route
        path="/demo"
        element={
          <RouteErrorBoundary>
            <Lazy>
              <DemoPage />
            </Lazy>
          </RouteErrorBoundary>
        }
      />
      {/* Login pages: they only exist when /config reports Supabase auth (see AuthLayout). */}
      <Route path="/login" element={<LoginPage />} />
      <Route path="/registro" element={<SignupPage />} />
      <Route path="/recuperar" element={<RecoverPage />} />
      <Route path="/restablecer" element={<ResetPasswordPage />} />
      <Route path="/terminos" element={<TermsPage />} />
      <Route path="/privacidad" element={<PrivacyPage />} />
      <Route path="/contacto" element={<ComplaintsPage />} />
      <Route
        element={
          <RequireAuth>
            <AppLayout />
          </RequireAuth>
        }
      >
        <Route path="/inicio" element={<HomePage />} />
        <Route path="/practica" element={<PracticePage />} />
        <Route path="/temas" element={<TopicsPage />} />
        <Route path="/preguntas" element={<QuestionsPage />} />
        <Route path="/documents" element={<DocumentsPage />} />
        <Route path="/goals" element={<GoalsPage />} />
        <Route path="/plan" element={<PlanPage />} />
        <Route path="/plan/:planId" element={<PlanDetailPage />} />
        <Route path="/session/:sessionId" element={<SessionPage />} />
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/cuenta" element={<SaasOnly><AccountPage /></SaasOnly>} />
        <Route path="/admin" element={<RequireAdmin><AdminPage /></RequireAdmin>} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
