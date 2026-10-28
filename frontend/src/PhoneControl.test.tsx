import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { PhoneControlPanel } from "./components/PhoneControlPanel";
import { api } from "./api/client";

const device = { device_id: "fixture-phone", name: "Controlled phone", enabled: false, active: false, tasks: [] };
beforeEach(() => { vi.spyOn(api, "phoneControlStatus").mockResolvedValue([device]); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it("requires a reviewed exact grant and keeps actions disabled while phone session is off", async () => {
  const grant = vi.spyOn(api, "phoneControlGrant").mockResolvedValueOnce({ requires_confirmation: true, approval_id: "grant-1", preview: "Enable fixture-phone for app launch and Home only" })
    .mockResolvedValueOnce({ requires_confirmation: false });
  const decision = vi.spyOn(api, "companionDecision").mockResolvedValue({});
  render(<PhoneControlPanel />);
  fireEvent.click(await screen.findByText("Review enable app control"));
  expect(await screen.findByRole("dialog")).toHaveTextContent("fixture-phone");
  expect(grant).toHaveBeenCalledTimes(1);
  expect(screen.getByText("Open phone app")).toBeDisabled();
  fireEvent.click(screen.getByText("Confirm phone change"));
  await waitFor(() => expect(grant).toHaveBeenLastCalledWith("fixture-phone", true, "grant-1"));
  expect(decision).toHaveBeenCalledWith("grant-1", true);
  expect(screen.getByText("Open phone app")).toBeDisabled();
});

it("shows a queue receipt without claiming that the phone action completed", async () => {
  vi.mocked(api.phoneControlStatus).mockResolvedValue([{ ...device, enabled: true, active: true }]);
  const command = vi.spyOn(api, "phoneControlCommand").mockResolvedValue({ status: "queued", message: "Queued for the phone; awaiting device verification." });
  render(<PhoneControlPanel />);
  fireEvent.change(screen.getByLabelText("Phone app name"), { target: { value: "Reader" } });
  fireEvent.click(await screen.findByText("Open phone app"));
  expect(await screen.findByText(/awaiting device verification/)).toBeInTheDocument();
  expect(command).toHaveBeenCalledWith("fixture-phone", expect.any(String), "launch_app", "Reader", undefined);
  expect(screen.queryByText(/completed/)).toBeNull();
});

it("keeps Stop available during approval review without approving a change", async () => {
  vi.spyOn(api, "phoneControlGrant").mockResolvedValue({ requires_confirmation: true, approval_id: "grant-1", preview: "Review control" });
  const stop = vi.spyOn(api, "phoneControlStop").mockResolvedValue({ status: "stopped" });
  const decide = vi.spyOn(api, "companionDecision").mockResolvedValue({});
  render(<PhoneControlPanel />);
  fireEvent.click(await screen.findByText("Review enable app control"));
  await screen.findByRole("dialog");
  fireEvent.click(screen.getByText("Stop phone session"));
  await waitFor(() => expect(stop).toHaveBeenCalledWith("fixture-phone"));
  expect(decide).not.toHaveBeenCalled();
});
