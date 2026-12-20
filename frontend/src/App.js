import React, { useEffect } from "react";
import "@/App.css";
import { BrowserRouter, Routes, Route, Navigate, useLocation } from "react-router-dom";
import LandingPage from "@/components/LandingPage";
import PerformancePage from "@/components/PerformancePage";
import AnalystLocalTestPage from "@/components/analyst/AnalystLocalTestPage";
import AdminPanel from "@/components/AdminPanel";
import OperatorCockpit from "@/components/operator/OperatorCockpit";
import Dashboard from "@/pages/Dashboard";
import AuthPage from "@/pages/AuthPage";
import AuthCallback from "@/components/AuthCallback";
import ProtectedRoute from "@/components/ProtectedRoute";
import { AuthProvider } from "@/context/AuthContext";
import useVisitTracker from "@/hooks/useVisitTracker";
import HowItWorks from "@/pages/public/HowItWorks";
import Academy from "@/pages/public/Academy";
import Membership from "@/pages/public/Membership";
import About from "@/pages/public/About";
import Faq from "@/pages/public/Faq";
import Reviews from "@/pages/public/Reviews";
import GettingStarted from "@/pages/public/GettingStarted";
import Risk from "@/pages/public/Risk";
import Terms from "@/pages/public/Terms";
import Privacy from "@/pages/public/Privacy";
import CommunityLab from "@/pages/CommunityLab";

// M&Q University teacher avatar — persistent educational presence.
// Scripted-fallback widget served from the University site (single source,
// includes idle sway). Education only: it receives no dashboard state,
// calls no backend or trading-control endpoints, and cannot operate
// any control. Hidden on operator/admin surfaces and on /dashboard,
// where the signed-in duo dock already shows BOTH faces (Teacher +
// Enforcer); the global Teacher tile there only duplicates Teacher
// and its open panel (z-index 9999) can cover the Enforcer dock.
const MQ_TEACHER_SRC =
  "https://mrjosueayalaperez-dev.github.io/Mnqscalpstacks.-UNIVERSITY/assets/teacher-widget.js";
function TeacherAvatarEmbed() {
  const location = useLocation();
  useEffect(() => {
    const restricted =
      location.pathname.startsWith("/operator") ||
      location.pathname.startsWith("/admin") ||
      location.pathname.startsWith("/dashboard");
    if (restricted) {
      document.getElementById("mq-teacher")?.remove();
      document.getElementById("mq-teacher-script")?.remove();
      try { window.speechSynthesis?.cancel(); } catch (e) {}
      return;
    }
    const setEducationContext = () => {
      try {
        window.MQTeacher?.setContext({
          surface: "command-center-dashboard",
          mode: "education-only",
          note: "No live dashboard state supplied; explain concepts only, never invent prices or signals.",
        });
        window.MQTeacher?.setLesson("Command Center orientation", "dashboard");
      } catch (e) {}
    };
    if (window.MQTeacher && document.getElementById("mq-teacher")) { setEducationContext(); return; }
    if (document.getElementById("mq-teacher-script")) return;
    const script = document.createElement("script");
    script.id = "mq-teacher-script";
    script.src = MQ_TEACHER_SRC;
    script.async = true;
    script.onload = setEducationContext;
    document.body.appendChild(script);
  }, [location.pathname]);
  return null;
}

function AppRoutes() {
  const location = useLocation(); // read hash from here, not window.location.hash (not reactive)
  useVisitTracker();
  // teacher avatar rendered below, outside route switch
  // Google OAuth returns with #session_id= — process it before any route/auth check
  if (location.hash?.includes("session_id=")) {
    return <AuthCallback />;
  }
  return (
    <>
    <TeacherAvatarEmbed />
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/how-it-works" element={<HowItWorks />} />
      <Route path="/academy" element={<Academy />} />
      <Route path="/membership" element={<Membership />} />
      <Route path="/about" element={<About />} />
      <Route path="/faq" element={<Faq />} />
      <Route path="/reviews" element={<Reviews />} />
      <Route path="/start" element={<GettingStarted />} />
      <Route path="/risk" element={<Risk />} />
      <Route path="/terms" element={<Terms />} />
      <Route path="/privacy" element={<Privacy />} />
      <Route path="/community-lab" element={<CommunityLab />} />
      <Route path="/auth" element={<AuthPage />} />
      <Route path="/performance" element={<PerformancePage />} />
      <Route path="/analyst-local-test" element={<AnalystLocalTestPage />} />
      <Route path="/dashboard" element={<ProtectedRoute><Dashboard /></ProtectedRoute>} />
      <Route path="/operator" element={<ProtectedRoute adminOnly><OperatorCockpit /></ProtectedRoute>} />
      <Route path="/admin" element={<ProtectedRoute adminOnly><AdminPanel /></ProtectedRoute>} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
    </>
  );
}

export default function AppRouter() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  );
}
