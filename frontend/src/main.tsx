import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { registerSW } from "virtual:pwa-register";

import { loadSession, Role } from "./lib/session";
import { HomePage, ParentLoginPage, ParentRegisterPage, PinLoginPage } from "./modules/auth/AuthPages";
import { LearnerHome } from "./modules/learner/LearnerPages";
import { ParentDashboard } from "./modules/parent/ParentPages";
import { TutorHome } from "./modules/tutor/TutorPages";
import "./styles.css";

registerSW({ immediate: true });

function RequireRole({ role, children }: { role: Role; children: JSX.Element }) {
  const s = loadSession();
  return s?.role === role ? children : <Navigate to="/" replace />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/parent/connexion" element={<ParentLoginPage />} />
        <Route path="/parent/inscription" element={<ParentRegisterPage />} />
        <Route path="/eleve/connexion" element={<PinLoginPage who="learner" />} />
        <Route path="/tuteur/connexion" element={<PinLoginPage who="tutor" />} />
        <Route path="/parent" element={<RequireRole role="parent"><ParentDashboard /></RequireRole>} />
        <Route path="/eleve" element={<RequireRole role="learner"><LearnerHome /></RequireRole>} />
        <Route path="/tuteur" element={<RequireRole role="tutor"><TutorHome /></RequireRole>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
