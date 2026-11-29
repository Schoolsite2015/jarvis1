import { useEffect, useState } from "react";
import { api } from "../api/client";
import { Banner, Button, Card } from "./ui";

export function DesktopPreferencesPanel() {
  const [state, setState] = useState<{
    launcher_available: boolean;
    launch_at_sign_in: boolean;
    conflicting_entry: boolean;
  } | null>(null);
  const [message, setMessage] = useState("");

  const refresh = () =>
    api
      .executeTool("get_desktop_settings")
      .then((result) => {
        if (result.success) setState(result.output);
      })
      .catch(() => {});

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 10000);
    return () => clearInterval(timer);
  }, []);

  const requestChange = async () => {
    try {
      const result = await api.executeTool("configure_desktop_startup", {
        enabled: !state?.launch_at_sign_in,
      });
      setMessage(
        result.requires_confirmation
          ? "Approval requested. Open Home or Activity to review the exact Windows startup change."
          : result.error || "Setting updated."
      );
      refresh();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Startup setting unavailable");
    }
  };

  return (
    <Card as="section" aria-label="Desktop preferences" padding="sm" className="space-y-3">
      <h3 className="text-sm font-semibold text-text">Windows desktop</h3>
      <p className="text-xs text-text-2 leading-relaxed">
        Launch at sign-in:{" "}
        <strong className="text-text">
          {state ? (state.launch_at_sign_in ? "Enabled" : "Disabled") : "Checking…"}
        </strong>
        . Closing the window quits JARVIS; use the system tray to hide the dashboard while
        reminders continue.
      </p>
      <div>
        <Button
          type="button"
          variant="secondary"
          disabled={!state?.launcher_available || state.conflicting_entry}
          onClick={requestChange}
        >
          {state?.launch_at_sign_in ? "Disable" : "Enable"} at sign-in · requires approval
        </Button>
      </div>
      {state?.conflicting_entry && (
        <Banner tone="warning" role="alert">
          An existing startup entry belongs to a different launcher and has been preserved.
        </Banner>
      )}
      {message && (
        <Banner tone="neutral" role="status">
          {message}
        </Banner>
      )}
    </Card>
  );
}
