import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Button, ConfirmDialog, ConsentCard, Select, Tabs } from "./components/ui";
import { applyThemeDom } from "./theme/theme";
import { formatKolkataAbsolute, formatKolkataRelative, formatRunCount, formatScheduleType } from "./utils/format";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("JARVIS Phase 2 Design System", () => {
  it("formats timestamps in Asia/Kolkata and humanizes schedule metadata", () => {
    expect(formatKolkataAbsolute("2026-10-26T01:26:39.289004+00:00")).toBe("26 Oct, 6:56 AM");
    const fixedNow = new Date("2026-10-30T15:00:00+05:30");
    expect(formatKolkataRelative("2026-10-30T20:03:05+05:30", fixedNow)).toBe("Today, 8:03 PM");
    expect(formatKolkataRelative("2026-10-29T09:15:00+05:30", fixedNow)).toBe("Yesterday, 9:15 AM");
    expect(formatScheduleType("once")).toBe("One-time");
    expect(formatRunCount(0)).toBe("Never run");
    expect(formatRunCount(1)).toBe("Ran once");
    expect(formatRunCount(3)).toBe("Ran 3 times");
  });

  it("renders custom accessible Select without native <select> and supports keyboard selection", () => {
    const onChange = vi.fn();
    const { container } = render(
      <Select
        label="Availability status"
        value="available"
        onChange={onChange}
        options={[
          { value: "available", label: "Available" },
          { value: "busy", label: "Busy" },
          { value: "meeting", label: "Meeting" },
        ]}
      />
    );
    expect(container.querySelector("select")).toBeNull();
    const trigger = screen.getByRole("combobox", { name: "Availability status" });
    expect(screen.getByLabelText("Availability status")).toBe(trigger);

    fireEvent.keyDown(trigger, { key: "ArrowDown" });
    expect(screen.getByRole("listbox", { name: "Availability status" })).toBeInTheDocument();
    fireEvent.keyDown(trigger, { key: "ArrowDown" });
    fireEvent.keyDown(trigger, { key: "Enter" });
    expect(onChange).toHaveBeenCalledWith("busy");
  });

  it("traps focus inside ConfirmDialog with default focus on Cancel and renders ConsentCard", async () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    render(
      <>
        <ConsentCard checked={false} onChange={() => {}} label="I consent to speech processing" />
        <ConfirmDialog
          open
          onCancel={onCancel}
          onConfirm={onConfirm}
          title="Delete reminder?"
          description="This permanently removes the reminder."
          targetName="Evening revision"
          confirmLabel="Delete reminder"
        />
      </>
    );

    const cancelBtn = screen.getByRole("button", { name: "Cancel" });
    await waitFor(() => expect(cancelBtn).toHaveFocus());
    expect(screen.getByText("Evening revision")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete reminder" }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
    fireEvent.keyDown(document, { key: "Escape" });
    expect(onCancel).toHaveBeenCalledTimes(1);
  });

  it("switches Tabs between segmented and underline modes and applies Night/Day theme DOM attributes", () => {
    const { rerender } = render(
      <Tabs
        activeId="a"
        onChange={() => {}}
        items={[
          { id: "a", label: "One" },
          { id: "b", label: "Two" },
        ]}
      />
    );
    expect(screen.getByRole("tab", { name: "One" })).toHaveAttribute("aria-selected", "true");

    rerender(
      <Tabs
        activeId="t1"
        onChange={() => {}}
        items={[
          { id: "t1", label: "T1" },
          { id: "t2", label: "T2" },
          { id: "t3", label: "T3" },
          { id: "t4", label: "T4" },
          { id: "t5", label: "T5" },
        ]}
      />
    );
    expect(screen.getAllByRole("tab")).toHaveLength(5);

    expect(applyThemeDom("day", "peach")).toBe("day");
    expect(document.documentElement).toHaveAttribute("data-theme", "day");
    expect(document.documentElement).toHaveAttribute("data-accent", "peach");
    expect(applyThemeDom("night", "volt")).toBe("night");

    render(<Button disabled disabledReason="Needs approval">Blocked</Button>);
    expect(screen.getByRole("button", { name: "Blocked" })).toHaveAttribute("title", "Needs approval");
  });
});
