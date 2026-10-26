import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { CompanionPanel } from "./components/CompanionPanel";
import { api } from "./api/client";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });
it("requires review and a desktop decision before displaying a pairing code", async () => {
  vi.spyOn(api, "companionDevices").mockResolvedValue([]);
  const pair = vi.spyOn(api, "companionPair").mockResolvedValueOnce({ requires_confirmation: true, approval_id: "pair-1", preview: "Pair CMF for chat only" }).mockResolvedValueOnce({ code: "123456", expires_in: 120 });
  const decision = vi.spyOn(api, "companionDecision").mockResolvedValue({});
  render(<CompanionPanel />);
  fireEvent.click(screen.getByText("Review pairing"));
  expect(await screen.findByRole("dialog")).toHaveTextContent("Pair CMF for chat only");
  expect(screen.queryByText("123456")).toBeNull();
  fireEvent.click(screen.getByText("Confirm this change"));
  expect(await screen.findByText("123456")).toBeInTheDocument();
  expect(decision).toHaveBeenCalledWith("pair-1", true);
  expect(pair).toHaveBeenLastCalledWith("CMF Phone 1 (A015)", "pair-1");
});
it("shows revocation preview and handles failure without claiming success", async () => {
  vi.spyOn(api, "companionDevices").mockResolvedValue([{ id: "phone-1", name: "My phone", revoked_at: null }]);
  vi.spyOn(api, "companionRevoke").mockResolvedValue({ requires_confirmation: true, approval_id: "revoke-1", preview: "Revoke My phone (phone-1)" });
  vi.spyOn(api, "companionDecision").mockRejectedValue(new Error("Approval expired"));
  render(<CompanionPanel />);
  fireEvent.click(await screen.findByText("Review revocation"));
  expect(await screen.findByRole("dialog")).toHaveTextContent("phone-1");
  fireEvent.click(screen.getByText("Confirm this change"));
  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Approval expired"));
  expect(screen.getByText(/Authorized for chat only/)).toBeInTheDocument();
  fireEvent.click(screen.getByText("Cancel"));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});
