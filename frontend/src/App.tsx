import { useEffect } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { BackendStatusBanner } from "@/components/BackendStatusBanner";
import { AuthProvider, useAuth } from "@/lib/auth";
import { prewarmBackend } from "@/lib/api";
import { AuthPage } from "@/pages/AuthPage";
import { ForgotPasswordPage } from "@/pages/ForgotPasswordPage";
import { ResetPasswordPage } from "@/pages/ResetPasswordPage";
import { CandidateDashboard } from "@/pages/CandidateDashboard";
import { RecruiterDashboard } from "@/pages/RecruiterDashboard";
import { JobDetail } from "@/pages/JobDetail";
import { InterviewPage } from "@/pages/InterviewPage";
import { ProtectedRoute } from "@/routes/ProtectedRoute";
import { RoleRedirect } from "@/routes/RoleRedirect";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

function HomeRedirect() {
  const { user, isLoading } = useAuth();
  if (isLoading) return <p className="p-8 text-center text-muted-foreground">Loading your account...</p>;
  return <Navigate to={user ? `/${user.role}` : "/login"} replace />;
}

function BackendPrewarm() {
  useEffect(() => {
    void prewarmBackend().catch((error: unknown) => {
      console.warn("Backend health pre-warm failed.", error);
    });
  }, []);
  return null;
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter
          future={{
            v7_startTransition: true,
            v7_relativeSplatPath: true,
          }}
        >
          <BackendPrewarm />
          <BackendStatusBanner />
          <Routes>
            <Route path="/" element={<HomeRedirect />} />
            <Route path="/login" element={<AuthPage mode="login" />} />
            <Route path="/register" element={<AuthPage mode="register" />} />
            <Route path="/forgot-password" element={<ForgotPasswordPage />} />
            <Route path="/reset-password" element={<ResetPasswordPage />} />
            <Route
              path="/recruiter"
              element={
                <ProtectedRoute role="recruiter">
                  <RecruiterDashboard />
                </ProtectedRoute>
              }
            />
            <Route
              path="/jobs/:id"
              element={
                <ProtectedRoute role="recruiter">
                  <JobDetail />
                </ProtectedRoute>
              }
            />
            <Route
              path="/candidate"
              element={
                <ProtectedRoute role="candidate">
                  <CandidateDashboard />
                </ProtectedRoute>
              }
            />
            <Route path="/dashboard" element={<RoleRedirect />} />
            <Route
              path="/interview"
              element={
                <ProtectedRoute role="candidate">
                  <InterviewPage />
                </ProtectedRoute>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
