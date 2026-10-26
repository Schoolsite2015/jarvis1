import { configureDesktopConnection } from "./api/client";

declare global {
  interface Window {
    pywebview?: { api: { get_bootstrap: () => Promise<{ api_url: string; session_token: string }> } };
  }
}

export async function initializeDesktop(): Promise<void> {
  if (new URLSearchParams(window.location.search).get("desktop") !== "1") return;
  if (!window.pywebview) {
    await new Promise<void>((resolve, reject) => {
      const timeout = window.setTimeout(() => reject(new Error("Native connection timed out. Relaunch JARVIS.")), 15000);
      window.addEventListener("pywebviewready", () => { clearTimeout(timeout); resolve(); }, { once: true });
    });
  }
  const bridge = window.pywebview;
  if (!bridge) throw new Error("Native connection unavailable");
  const connection = await bridge.api.get_bootstrap();
  configureDesktopConnection(connection.api_url, connection.session_token);
}
