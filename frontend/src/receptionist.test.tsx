import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api } from "./api/client";
import { CallAudioClient } from "./calls/audio";
import { CallCenterPanel } from "./components/CallCenterPanel";

const snapshot = { availability: {state:"unknown",until_at:null,note:""}, providers: {recognition:"Whisper base CPU",hindi_voice:"Personal test voice"}, active_calls:[], summaries:[] };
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
