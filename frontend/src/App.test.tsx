import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import App from "./App";

describe("App HUD Skeleton", () => {
  it("renders JARVIS HUD title and phase information", () => {
    render(<App />);
    expect(screen.getByText("JARVIS HUD")).toBeInTheDocument();
    expect(screen.getByText(/Phase 0: Foundation & Core Architecture/i)).toBeInTheDocument();
  });

  it("renders the primary subsystem panels", () => {
    render(<App />);
    expect(screen.getByText("Core Subsystem")).toBeInTheDocument();
    expect(screen.getByText("Security Matrix")).toBeInTheDocument();
    expect(screen.getByText("Local Brain")).toBeInTheDocument();
  });
});
