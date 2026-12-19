import "@fontsource-variable/fraunces";
import "@fontsource-variable/fraunces/wght-italic.css";
import "@fontsource-variable/inter";
import "@fontsource/kalam/400.css";
import "@fontsource/kalam/700.css";
import "@fontsource/tiro-devanagari-hindi/400.css";
import "./design/global.css";

import { MotionConfig } from "motion/react";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "react-router";

import { NameDialogProvider } from "./components/NameDialog";
import { ToastProvider } from "./components/Toast";
import { router } from "./router";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MotionConfig reducedMotion="user">
      <ToastProvider>
        <NameDialogProvider>
          <RouterProvider router={router} />
        </NameDialogProvider>
      </ToastProvider>
    </MotionConfig>
  </StrictMode>,
);
