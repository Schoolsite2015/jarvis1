import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./index.css";
import { initializeDesktop } from "./desktop";
import { applyThemeDom, getInitialAccent, getInitialThemePreference } from "./theme/theme";

applyThemeDom(getInitialThemePreference(), getInitialAccent());

const rootElement = document.getElementById("root");
initializeDesktop()
  .then(() => {
    if (rootElement) {
      ReactDOM.createRoot(rootElement).render(
        <React.StrictMode>
          <App />
        </React.StrictMode>
      );
    }
  })
  .catch((error: unknown) => {
    if (rootElement) {
      rootElement.textContent = error instanceof Error ? error.message : "JARVIS startup unavailable";
    }
  });
