import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api } from "./api/client";
import { CallAudioClient } from "./calls/audio";
import { CallCenterPanel } from "./components/CallCenterPanel";
import { SettingsView } from "./components/SettingsView";

const snapshot = {
  availability: { state: "unknown", until_at: null, note: "" },
  brief: {
    availability_status: "busy",
    until_when: "5:00 PM",
    what_to_say: "I am in a meeting.",
    collect_fields: ["name", "reason", "callback_number"],
    urgent_rule: "Urgent if family emergency",
    never_share: "Never share Aadhaar or OTPs.",
  },
  provider_config: {
    provider: "gemini_live",
    model: "gemini-3.8-live",
    api_key_configured: false,
    api_key_hint: null,
  },
  providers: { recognition: "Whisper base CPU", hindi_voice: "Personal test voice" },
  active_calls: [],
  summaries: [],
};
beforeEach(() => {
  vi.spyOn(api,"receptionistStatus").mockResolvedValue(snapshot);
  vi.spyOn(api,"companionDevices").mockResolvedValue([]);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

it("requires explicit consent before starting the controlled call and shows real limits", async () => {
  const start=vi.spyOn(CallAudioClient.prototype,"start").mockResolvedValue();
  vi.spyOn(CallAudioClient.prototype,"stop").mockResolvedValue();
  render(<CallCenterPanel/>);
  const button=screen.getByRole("button",{name:"Start controlled test call"});
  expect(button).toBeDisabled();
  expect(screen.getByText(/Hindi and Hinglish recognition is experimental/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("checkbox")); fireEvent.click(button);
  await waitFor(() => expect(start).toHaveBeenCalledWith("en",true,expect.any(Function)));
  expect(screen.getByText("No active call.")).toBeInTheDocument();
});

it("holds the exact availability preview until the owner confirms", async () => {
  vi.spyOn(CallAudioClient.prototype,"stop").mockResolvedValue();
  const change=vi.spyOn(api,"receptionistAvailability").mockResolvedValueOnce({requires_confirmation:true,approval_id:"call-test",preview:{state:"busy"}}).mockResolvedValueOnce({success:true});
  const decision=vi.spyOn(api,"companionDecision").mockResolvedValue({});
  render(<CallCenterPanel/>);
  fireEvent.click(screen.getByRole("combobox",{name:"Receptionist availability"}));
  fireEvent.click(screen.getByRole("option",{name:"Busy"}));
  fireEvent.click(screen.getByText("Review availability change"));
  expect(await screen.findByRole("dialog")).toHaveTextContent("busy");
  expect(decision).not.toHaveBeenCalled();
  const original=change.mock.calls[0][0];
  expect(original.state).toBe("busy");
  fireEvent.click(screen.getByText("Confirm this change"));
  await waitFor(() => expect(change).toHaveBeenCalledTimes(2));
  expect(decision).toHaveBeenCalledWith("call-test",true);
  expect(change.mock.calls[1][0]).toEqual({...original,approval_id:"call-test"});
});

it("stops capture and the server session from the visible stop control", async () => {
  const stop=vi.spyOn(CallAudioClient.prototype,"stop").mockResolvedValue();
  const server=vi.spyOn(api,"receptionistStop").mockResolvedValue({status:"stopped"});
  render(<CallCenterPanel/>);
  fireEvent.click(screen.getByRole("button",{name:"Stop receptionist"}));
  await waitFor(() => expect(server).toHaveBeenCalledOnce());
  expect(stop).toHaveBeenCalledOnce();
});

it("stops a microphone returned after a cancelled permission request", async () => {
  let release!: (value:any)=>void;
  const media=vi.fn(() => new Promise((resolve) => {release=resolve;}));
  const trackStop=vi.fn(), contextClose=vi.fn();
  vi.stubGlobal("navigator",{mediaDevices:{getUserMedia:media}});
  vi.stubGlobal("AudioContext",class {sampleRate=16000;state="running";async resume(){} async close(){contextClose();this.state="closed";}});
  const lab=vi.spyOn(api,"receptionistLab").mockResolvedValue({});
  const client=new CallAudioClient();
  const started=client.start("en",true,vi.fn());
  const rejected=expect(started).rejects.toThrow("cancelled");
  await waitFor(() => expect(media).toHaveBeenCalledOnce());
  await client.stop(); release({getTracks:()=>[{stop:trackStop}]});
  await rejected;
  expect(trackStop).toHaveBeenCalledOnce(); expect(contextClose).toHaveBeenCalledOnce(); expect(lab).not.toHaveBeenCalled();
});

it("applies a Call Brief immediately without approval and shows rich call summaries", async () => {
  vi.spyOn(CallAudioClient.prototype, "stop").mockResolvedValue();
  const parseBrief = vi.spyOn(api, "parseReceptionistBrief").mockResolvedValue({
    availability_status: "meeting",
    until_when: "6:00 PM",
    what_to_say: "I am in a meeting until 6 PM.",
    collect_fields: ["name", "reason", "callback_number"],
    urgent_rule: "Urgent if family",
    never_share: "Aadhaar, OTP",
  });
  vi.spyOn(api, "receptionistStatus").mockResolvedValue({
    ...snapshot,
    summaries: [
      {
        id: "sum-1",
        started_at: 1730000000,
        summary: {
          caller: "Rohan",
          language: "hinglish",
          reason_text: "Project demo reschedule",
          message_text: "Moved demo to 4 PM tomorrow.",
          urgency_level: "urgent",
          suggested_action: "Follow up promptly — caller flagged urgent matter.",
          provider: "gemini_live",
          callback: { value: true },
        },
      },
    ],
  });
  render(<CallCenterPanel />);
  expect(await screen.findByText(/no Gemini API key is configured yet/)).toBeInTheDocument();
  expect(screen.getByText("Caller: Rohan")).toBeInTheDocument();
  expect(screen.getByText(/Language: hinglish · Reason: Project demo reschedule/)).toBeInTheDocument();
  expect(screen.getByText(/Suggested action: Follow up promptly/)).toBeInTheDocument();

  const briefInput = screen.getByLabelText("Quick call brief input");
  fireEvent.change(briefInput, {
    target: { value: "I'm in a meeting until 6 PM, urgent if family." },
  });
  fireEvent.click(screen.getByRole("button", { name: "Apply brief" }));
  await waitFor(() =>
    expect(parseBrief).toHaveBeenCalledWith(
      "I'm in a meeting until 6 PM, urgent if family.",
      "text",
      true
    )
  );
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(await screen.findByText(/Call brief applied immediately/)).toBeInTheDocument();
});

it("configures Gemini Live provider, model name, and DPAPI key in Settings without leaking plaintext", async () => {
  vi.spyOn(api, "getWeatherSettings").mockRejectedValue(new Error("unused"));
  vi.spyOn(api, "getLatestBenchmark").mockResolvedValue([]);
  vi.spyOn(api, "getModelRoleConfig").mockRejectedValue(new Error("unused"));
  vi.spyOn(api, "receptionistSettings").mockResolvedValue({
    provider: "gemini_live",
    model: "gemini-3.8-live",
    voice_name: "Kore",
    api_version: "v1beta",
    api_key_configured: true,
    api_key_hint: "••••9876",
    suggested_models: ["gemini-3.8-live", "gemini-3.1-flash-live-preview"],
  });
  const saveSettings = vi.spyOn(api, "updateReceptionistSettings").mockResolvedValue({
    provider: "local_offline",
    model: "gemini-3.1-flash-live-preview",
    api_key_configured: true,
    api_key_hint: "••••4321",
  });

  render(
    <SettingsView
      autonomyLevel="Balanced"
      onAutonomyChange={vi.fn()}
      installedModels={["llama3.2:3b"]}
      activeModel="llama3.2:3b"
      onSelectModel={vi.fn()}
      isBenchmarking={false}
      onRunBenchmark={vi.fn()}
      metrics={{ cpu_percent: 10, ram_used_gb: 4, ram_total_gb: 16 }}
      connectionStatus="connected"
      allowlist={{}}
      onAddApp={vi.fn()}
      onRemoveApp={vi.fn()}
      onAddFolder={vi.fn()}
      onRemoveFolder={vi.fn()}
      onAddDomain={vi.fn()}
      onRemoveDomain={vi.fn()}
      onWipeData={vi.fn()}
    />
  );

  fireEvent.click(screen.getByRole("button", { name: /Voice & Speech/ }));
  expect(await screen.findByText(/API key saved \(••••9876\)/)).toBeInTheDocument();

  const modelInput = screen.getByLabelText("Realtime live model name");
  fireEvent.change(modelInput, { target: { value: "gemini-3.1-flash-live-preview" } });
  const keyInput = screen.getByLabelText("Gemini API Key");
  fireEvent.change(keyInput, { target: { value: "synthetic-test-key-4321" } });

  fireEvent.click(screen.getByRole("combobox", { name: "Call Center Voice Provider" }));
  fireEvent.click(screen.getByRole("option", { name: /Offline fallback/ }));

  fireEvent.click(screen.getByRole("button", { name: "Save Call Voice Settings" }));
  await waitFor(() =>
    expect(saveSettings).toHaveBeenCalledWith(
      expect.objectContaining({
        provider: "local_offline",
        model: "gemini-3.1-flash-live-preview",
        api_key: "synthetic-test-key-4321",
      })
    )
  );
  expect((keyInput as HTMLInputElement).value).toBe("");
});
