import { act, renderHook } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { setSessionToken, clearSessionToken } from "./api/client";
import { useJarvisWebSocket } from "./hooks/useJarvisWebSocket";

class LocalSocket {
  static OPEN = 1;
  static CONNECTING = 0;
  readyState = 1;
  send = vi.fn();
  close = vi.fn();
}

afterEach(() => { clearSessionToken(); vi.unstubAllGlobals(); });

it("opens one microphone request and discards a late stream after emergency stop", async () => {
  setSessionToken("unit-test-session-value-12345678901234567890");
  vi.stubGlobal("WebSocket", LocalSocket);
  let resolveCapture!: (stream: MediaStream) => void;
  const capture = new Promise<MediaStream>((resolve) => { resolveCapture = resolve; });
  const getUserMedia = vi.fn().mockReturnValue(capture);
  vi.stubGlobal("navigator", {mediaDevices: {getUserMedia}});
  const stop = vi.fn();
  const stream = {getTracks: () => [{stop}]} as unknown as MediaStream;
  const {result, unmount} = renderHook(() => useJarvisWebSocket());
  let pending!: Promise<void>;
  act(() => { pending = result.current.startRecording(); result.current.startRecording(); });
  expect(getUserMedia).toHaveBeenCalledTimes(1);
  act(() => { result.current.toggleKillSwitch(true); });
  await act(async () => { resolveCapture(stream); await pending; });
  expect(stop).toHaveBeenCalledOnce();
  expect(result.current.isRecording).toBe(false);
  expect(result.current.killSwitchActive).toBe(true);
  unmount();
});
