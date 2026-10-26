import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApplicationsPanel } from "./components/ApplicationsPanel";

describe("application index HUD", () => {
  afterEach(() => vi.restoreAllMocks());
  it("shows discovered apps, permission boundaries, search, and refresh", async () => {
    const fetcher = vi.spyOn(globalThis, "fetch").mockResolvedValue({ ok: true, json: async () => ({
      applications: [
        { id: "1", display_name: "Calculator", application_type: "packaged", enabled: true },
        { id: "2", display_name: "Other Editor", application_type: "win32", enabled: false },
      ], errors: [],
    }) } as Response);
    render(<ApplicationsPanel />);
    await screen.findByText("Calculator");
    expect(screen.getByText("Not enabled")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Search applications"), { target: { value: "Calc" } });
    expect(screen.queryByText("Other Editor")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Refresh applications" }));
    await waitFor(() => expect(fetcher).toHaveBeenLastCalledWith(expect.stringContaining("refresh=true"), expect.any(Object)));
  });
  it("reports unavailable discovery honestly", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({ ok: false, status: 401 } as Response);
    render(<ApplicationsPanel />);
    expect(await screen.findByRole("alert")).toHaveTextContent("unavailable (401)");
  });
});
