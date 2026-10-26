import { act, renderHook } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { setSessionToken, clearSessionToken } from "./api/client";
import { useJarvisWebSocket } from "./hooks/useJarvisWebSocket";

class PreferenceSocket {
  static OPEN = 1;
  static CONNECTING = 0;
  static current: PreferenceSocket;
  readyState = 1;
  send = vi.fn();
  close = vi.fn();
  onmessage?: (event: {data: string}) => void;
  constructor() { PreferenceSocket.current = this; }
  emit(event: object) { this.onmessage?.({data: JSON.stringify(event)}); }
}

afterEach(() => { clearSessionToken(); vi.unstubAllGlobals(); });

it("keeps the previous model on save failure and shows the backend error", () => {
  setSessionToken("unit-test-session-value-12345678901234567890");
  vi.stubGlobal("WebSocket", PreferenceSocket);
  const {result, unmount} = renderHook(() => useJarvisWebSocket());
  act(() => { PreferenceSocket.current.emit({type: "connection_ack", active_model: "old:1"}); });
  act(() => { result.current.selectModel("chosen:1"); });
  expect(result.current.activeModel).toBe("old:1");
  expect(PreferenceSocket.current.send).toHaveBeenCalledWith(JSON.stringify({type: "select_model", model: "chosen:1"}));
  act(() => { PreferenceSocket.current.emit({type: "error", message: "Model preference could not be saved; current selection kept"}); });
  expect(result.current.activeModel).toBe("old:1");
  expect(result.current.notifications[0].message).toContain("could not be saved");
  unmount();
});

it("reports persistence only after the server confirms its database write", () => {
  setSessionToken("unit-test-session-value-12345678901234567890");
  vi.stubGlobal("WebSocket", PreferenceSocket);
  const {result, unmount} = renderHook(() => useJarvisWebSocket());
  act(() => { PreferenceSocket.current.emit({type: "model_selected", model: "chosen:1", persisted: true}); });
  expect(result.current.activeModel).toBe("chosen:1");
  expect(result.current.notifications[0].message).toBe("Saved fast chat model: chosen:1");
  unmount();
});
