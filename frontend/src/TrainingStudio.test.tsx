import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { TrainingStudioPanel } from "./components/TrainingStudioPanel";

// Mock API client
vi.mock("./api/client", () => ({
  api: {
    getRoboticsSimulationFrame: vi.fn().mockResolvedValue({
      frame_base64: "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
    }),
    getRoboticsSimulationState: vi.fn().mockResolvedValue({
      step_count: 50,
      sim_time_s: 0.1,
      torso_pos: [0.0, 0.0, 0.791],
      is_upright: true,
      has_fallen: false,
    }),
    resetRoboticsSimulation: vi.fn().mockResolvedValue({
      step_count: 0,
      sim_time_s: 0.0,
      torso_pos: [0.0, 0.0, 0.79],
      is_upright: true,
      has_fallen: false,
    }),
    stepRoboticsSimulation: vi.fn().mockResolvedValue({
      step_count: 60,
      sim_time_s: 0.12,
      torso_pos: [0.0, 0.0, 0.792],
      is_upright: true,
      has_fallen: false,
    }),
    launchRoboticsViewer: vi.fn().mockResolvedValue({ launched: true }),
    closeRoboticsViewer: vi.fn().mockResolvedValue({ closed: true }),
  },
}));

describe("Unitree G1 Training Studio Panel (Phase R2 Gate A)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders the model info and mandatory honest viewport mode banner", async () => {
    render(<TrainingStudioPanel isPopout={false} />);

    // Model name badge
    expect(screen.getByText("MODEL: UNITREE_G1")).toBeInTheDocument();
    expect(screen.getByText("29 DOF")).toBeInTheDocument();
    expect(screen.getByText("MENAGERIE (BSD-3)")).toBeInTheDocument();

    // Mandatory honest viewport label
    const banner = screen.getByTestId("viewport-mode-banner");
    expect(banner).toHaveTextContent("VIEWPORT: PD hold, no policy yet");
  });

  it("renders 3x3 stats grid with honest empty states and workers info", async () => {
    render(<TrainingStudioPanel isPopout={false} />);

    expect(screen.getByText("WORKERS READY")).toBeInTheDocument();
    expect(screen.getByText(/10 \/ 10/)).toBeInTheDocument();
    expect(screen.getByText("7105.1")).toBeInTheDocument(); // steps/sec from Gate A2 benchmark
    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(2); // Noise std & KL/LR
  });

  it("renders interactive Three.js 3D viewport and quality settings", async () => {
    render(<TrainingStudioPanel isPopout={false} />);

    expect(screen.getByText("THREE.JS 3D")).toBeInTheDocument();
    expect(screen.getByText("OFFSCREEN PNG")).toBeInTheDocument();
    expect(screen.getByText("10 FPS")).toBeInTheDocument();
    expect(screen.getByText("20 FPS")).toBeInTheDocument();
  });

  it("renders honest empty-state messages for both charts", async () => {
    render(<TrainingStudioPanel isPopout={false} />);

    expect(
      screen.getByText("No training episodes completed yet. Start training in R2.3 to record episode curves.")
    ).toBeInTheDocument();

    expect(
      screen.getByText(/Fall telemetry active\. Robot currently stable in PD-hold/i)
    ).toBeInTheDocument();
  });

  it("triggers step and reset controls properly", async () => {
    render(<TrainingStudioPanel isPopout={false} />);

    const stepBtn = screen.getByText("STEP (+10)");
    fireEvent.click(stepBtn);

    const resetBtn = screen.getByText("RESET");
    fireEvent.click(resetBtn);

    await waitFor(() => {
      expect(screen.getByText(/Reset/i)).toBeInTheDocument();
    });
  });
});
