import "@fontsource/inter/400.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import "@fontsource/archivo/800-italic.css";
import "@fontsource/archivo/900-italic.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { registerSW } from "virtual:pwa-register";

import { loadSession, Role } from "./lib/session";
import { HomePage, ParentLoginPage, ParentRegisterPage, PinLoginPage } from "./modules/auth/AuthPages";
import { PaymentsPage, TutorBalancePage } from "./modules/billing/BillingPages";
import { AvailabilityPage, ParentCalendarPage } from "./modules/calendar/CalendarPages";
import { SessionDetailPage } from "./modules/calendar/SessionActions";
import { GroupChatPage, TutorGroupsPage, TutorMessagesPage } from "./modules/chat/ChatPages";
import { CatalogPage } from "./modules/catalog/CatalogPage";
import { ParentDiagnosticPage, TakeTestPage } from "./modules/diagnostics/DiagnosticPages";
import { LearnerHome } from "./modules/learner/LearnerPages";
import { NotificationsPage } from "./modules/notifications/NotificationPages";
import { ApplyPage } from "./modules/recruitment/RecruitmentPages";
import { ParentDashboard } from "./modules/parent/ParentPages";
import { LandingPage } from "./modules/landing/LandingPage";
import { LearnerAbsencePage, TutorAbsencesPage } from "./modules/staffing/StaffingPages";
import { TutorHome } from "./modules/tutor/TutorPages";
import "./styles.css";
import { initInstallCapture } from "./lib/install";
import { InstallPage } from "./modules/install/InstallSection";
import { LearnerStudyPage, ParentProgressPage, TutorPedagogyPage } from "./modules/pedagogy/PedagogyPages";
import { ContestDetailPage, ContestsPage, DirectionAssistantPage, MockExamPage } from "./modules/contests/ContestPages";
import { StudentHome, StudyAssistantPage, TutorStudentMissionsPage } from "./modules/campus/CampusPages";

initInstallCapture();
registerSW({ immediate: true });
void import("./lib/offline").then((m) => m.flushQueue());

function RequireAuth({ children }: { children: JSX.Element }) {
  return loadSession() ? children : <Navigate to="/commencer" replace />;
}

function RequireRole({ role, children }: { role: Role; children: JSX.Element }) {
  const s = loadSession();
  return s?.role === role ? children : <Navigate to="/commencer" replace />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/commencer" element={<HomePage />} />
        <Route path="/parent/connexion" element={<ParentLoginPage />} />
        <Route path="/parent/inscription" element={<ParentRegisterPage />} />
        <Route path="/eleve/connexion" element={<PinLoginPage who="learner" />} />
        <Route path="/tuteur/connexion" element={<PinLoginPage who="tutor" />} />
        <Route path="/offres" element={<CatalogPage />} />
        <Route path="/installer" element={<InstallPage />} />
        <Route path="/notifications" element={<RequireAuth><NotificationsPage /></RequireAuth>} />
        <Route path="/parent/calendrier" element={<RequireRole role="parent"><ParentCalendarPage /></RequireRole>} />
        <Route path="/parent/paiements" element={<RequireRole role="parent"><PaymentsPage /></RequireRole>} />
        <Route path="/parent/seance/:sessionId" element={<RequireRole role="parent"><SessionDetailPage /></RequireRole>} />
        <Route path="/eleve/seance/:sessionId" element={<RequireRole role="learner"><SessionDetailPage /></RequireRole>} />
        <Route path="/tuteur/seance/:sessionId" element={<RequireRole role="tutor"><SessionDetailPage /></RequireRole>} />
        <Route path="/tuteur/solde" element={<RequireRole role="tutor"><TutorBalancePage /></RequireRole>} />
        <Route path="/tuteur/messages" element={<RequireRole role="tutor"><TutorMessagesPage /></RequireRole>} />
        <Route path="/tuteur/groupes" element={<RequireRole role="tutor"><TutorGroupsPage /></RequireRole>} />
        <Route path="/tuteur/groupes/:groupId" element={<RequireRole role="tutor"><GroupChatPage /></RequireRole>} />
        <Route path="/tuteur/disponibilites" element={<RequireRole role="tutor"><AvailabilityPage /></RequireRole>} />
        <Route path="/tuteur/absences" element={<RequireRole role="tutor"><TutorAbsencesPage /></RequireRole>} />
        <Route path="/parent/enfant/:learnerId/absence" element={<RequireRole role="parent"><LearnerAbsencePage /></RequireRole>} />
        <Route path="/devenir-tuteur" element={<ApplyPage />} />
        <Route path="/parent/enfant/:learnerId/diagnostic" element={<RequireRole role="parent"><ParentDiagnosticPage /></RequireRole>} />
        <Route path="/eleve/test/:subjectId" element={<RequireRole role="learner"><TakeTestPage /></RequireRole>} />
        <Route path="/parent/enfant/:learnerId/progression" element={<RequireRole role="parent"><ParentProgressPage /></RequireRole>} />
        <Route path="/eleve/documents" element={<RequireRole role="learner"><LearnerStudyPage /></RequireRole>} />
        <Route path="/tuteur/suivi" element={<RequireRole role="tutor"><TutorPedagogyPage /></RequireRole>} />
        <Route path="/concours" element={<RequireAuth><ContestsPage /></RequireAuth>} />
        <Route path="/concours/:contestId" element={<RequireAuth><ContestDetailPage /></RequireAuth>} />
        <Route path="/test-blanc/:mockId" element={<RequireAuth><MockExamPage /></RequireAuth>} />
        <Route path="/tuteur/direction" element={<RequireRole role="tutor"><DirectionAssistantPage /></RequireRole>} />
        <Route path="/etudiant/connexion" element={<ParentLoginPage who="student" />} />
        <Route path="/etudiant/inscription" element={<ParentRegisterPage who="student" />} />
        <Route path="/etudiant/assistant" element={<RequireRole role="student"><StudyAssistantPage /></RequireRole>} />
        <Route path="/etudiant" element={<RequireRole role="student"><StudentHome /></RequireRole>} />
        <Route path="/eleve/assistant" element={<RequireRole role="learner"><StudyAssistantPage /></RequireRole>} />
        <Route path="/tuteur/etudiants" element={<RequireRole role="tutor"><TutorStudentMissionsPage /></RequireRole>} />
        <Route path="/parent" element={<RequireRole role="parent"><ParentDashboard /></RequireRole>} />
        <Route path="/eleve" element={<RequireRole role="learner"><LearnerHome /></RequireRole>} />
        <Route path="/tuteur" element={<RequireRole role="tutor"><TutorHome /></RequireRole>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
