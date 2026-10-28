import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { CompanionPanel } from "./components/CompanionPanel";
import { api } from "./api/client";

afterEach(() => { cleanup(); vi.restoreAllMocks(); });
beforeEach(() => { vi.spyOn(api, "companionNetwork").mockResolvedValue({configured: false, listening: false}); vi.spyOn(api, "phoneControlStatus").mockResolvedValue([]); });
it("shows verified gateway state without claiming that the phone is connected", async () => {
  vi.spyOn(api, "companionDevices").mockResolvedValue([]);
  vi.mocked(api.companionNetwork).mockResolvedValue({configured:true,listening:true,url:"https://192.168.31.31:8443",fingerprint:"a".repeat(64)});
  render(<CompanionPanel/>);
  expect(await screen.findByText(/Encrypted gateway is listening/)).toBeInTheDocument();
  expect(screen.getByLabelText("Secure Wi-Fi connection address")).toHaveValue("https://192.168.31.31:8443#"+"a".repeat(64));
  vi.mocked(api.companionNetwork).mockResolvedValue({configured:true,listening:false,url:"https://192.168.31.31:8443",fingerprint:"a".repeat(64)});
  fireEvent.click(screen.getByText("Check gateway"));
  expect(await screen.findByText(/configured but not listening/)).toBeInTheDocument();
});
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
  expect(screen.getByText(/Paired · chat enabled/)).toBeInTheDocument();
  fireEvent.click(screen.getByText("Cancel"));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});

it("reviews the exact Wi-Fi startup change and refreshes only after approved execution", async () => {
  vi.spyOn(api, "companionDevices").mockResolvedValue([]);
  const network = {configured:true,listening:true,url:"https://192.168.31.31:8443",fingerprint:"a".repeat(64),start_with_jarvis:false};
  vi.mocked(api.companionNetwork).mockResolvedValue(network);
  const startup = vi.spyOn(api, "companionGatewayStartup")
    .mockResolvedValueOnce({requires_confirmation:true,approval_id:"wifi-1",preview:"Enable 192.168.31.31:8443 with certificate aaa; next JARVIS launch only"})
    .mockImplementationOnce(async () => {vi.mocked(api.companionNetwork).mockResolvedValue({...network,start_with_jarvis:true});return {requires_confirmation:false,takes_effect:"next_desktop_launch"};});
  const decision = vi.spyOn(api, "companionDecision").mockResolvedValue({});
  render(<CompanionPanel/>);
  fireEvent.click(await screen.findByText("Review enable Wi-Fi startup"));
  expect(await screen.findByRole("dialog")).toHaveTextContent("192.168.31.31:8443");
  expect(screen.getByText("Disabled")).toBeInTheDocument();
  expect(startup).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByText("Confirm this change"));
  expect(await screen.findByText("Review disable Wi-Fi startup")).toBeInTheDocument();
  expect(decision).toHaveBeenCalledWith("wifi-1",true);
  expect(startup).toHaveBeenLastCalledWith(true,"wifi-1");
  expect(screen.getByText(/Changing this preference does not stop/)).toBeInTheDocument();
});

it("cancels startup review without saving a preference", async () => {
  vi.spyOn(api, "companionDevices").mockResolvedValue([]);
  vi.mocked(api.companionNetwork).mockResolvedValue({configured:true,listening:true,url:"https://192.168.31.31:8443",fingerprint:"a".repeat(64),start_with_jarvis:true});
  const startup=vi.spyOn(api, "companionGatewayStartup").mockResolvedValue({requires_confirmation:true,approval_id:"wifi-2",preview:"Disable gateway startup"});
  const decision=vi.spyOn(api, "companionDecision").mockResolvedValue({});
  render(<CompanionPanel/>);
  fireEvent.click(await screen.findByText("Review disable Wi-Fi startup"));
  expect(await screen.findByRole("dialog")).toHaveTextContent("Disable gateway startup");
  fireEvent.click(screen.getByText("Cancel"));
  await waitFor(()=>expect(screen.queryByRole("dialog")).toBeNull());
  expect(decision).toHaveBeenCalledWith("wifi-2",false);
  expect(startup).toHaveBeenCalledTimes(1);
  expect(screen.getByText("Enabled")).toBeInTheDocument();
});
