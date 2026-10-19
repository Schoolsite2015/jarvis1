import React from "react";
import { OrbState } from "../types/hud";

interface CoreOrbProps {
  state: OrbState;
  onStateCycle?: () => void;
}

export const CoreOrb: React.FC<CoreOrbProps> = ({ state, onStateCycle }) => {
  const stateColorMap: Record<OrbState, { primary: string; secondary: string; label: string; glow: string }> = {
    idle: {
      primary: "#00f0ff",
      secondary: "#007799",
      label: "SYSTEM IDLE",
      glow: "rgba(0, 240, 255, 0.4)",
    },
    listening: {
      primary: "#00d2b4",
      secondary: "#008877",
      label: "AUDIO CAPTURE ACTIVE",
      glow: "rgba(0, 210, 180, 0.6)",
    },
    thinking: {
      primary: "#8b5cf6",
      secondary: "#5b21b6",
      label: "NEURAL PROCESSING",
      glow: "rgba(139, 92, 246, 0.6)",
    },
    speaking: {
      primary: "#38bdf8",
      secondary: "#0284c7",
      label: "TRANSMITTING AUDIO",
      glow: "rgba(56, 189, 248, 0.6)",
    },
    error: {
      primary: "#ef4444",
      secondary: "#991b1b",
      label: "KILL SWITCH / HALTED",
      glow: "rgba(239, 68, 68, 0.7)",
    },
  };

  const current = stateColorMap[state];

  return (
    <div
      className="core-orb-container"
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        padding: "1.5rem",
        cursor: onStateCycle ? "pointer" : "default",
        userSelect: "none",
      }}
      onClick={onStateCycle}
      title="Click to cycle orb state demo"
      role="region"
      aria-label={`Core Orb Status: ${current.label}`}
    >
      <div
        style={{
          position: "relative",
          width: "160px",
          height: "160px",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        {/* Outer Pulsing Glow */}
        <div
          className={`orb-glow orb-glow-${state}`}
          style={{
            position: "absolute",
            width: "140px",
            height: "140px",
            borderRadius: "50%",
            background: `radial-gradient(circle, ${current.primary} 0%, transparent 70%)`,
            opacity: 0.35,
            filter: "blur(20px)",
            transition: "all 0.5s ease",
          }}
        />

        {/* Outer Rotating SVG Rings */}
        <svg
          width="160"
          height="160"
          viewBox="0 0 160 160"
          style={{ position: "absolute", top: 0, left: 0 }}
        >
          {/* Outer Dashed Orbit */}
          <circle
            cx="80"
            cy="80"
            r="72"
            fill="none"
            stroke={current.primary}
            strokeWidth="1.5"
            strokeDasharray="6 8"
            opacity="0.4"
            className={`orbit-ring-outer orbit-ring-${state}`}
          />
          {/* Middle Segmented Arc */}
          <circle
            cx="80"
            cy="80"
            r="56"
            fill="none"
            stroke={current.secondary}
            strokeWidth="2"
            strokeDasharray="28 14 10 14"
            opacity="0.6"
            className={`orbit-ring-mid orbit-ring-${state}`}
          />
          {/* Inner Counter-Rotating Ring */}
          <circle
            cx="80"
            cy="80"
            r="42"
            fill="none"
            stroke={current.primary}
            strokeWidth="1"
            strokeDasharray="16 8"
            opacity="0.8"
            className={`orbit-ring-inner orbit-ring-${state}`}
          />
        </svg>

        {/* Central Core Sphere */}
        <div
          className={`core-sphere core-sphere-${state}`}
          style={{
            width: "56px",
            height: "56px",
            borderRadius: "50%",
            background: `radial-gradient(circle at 35% 35%, #ffffff 0%, ${current.primary} 45%, ${current.secondary} 100%)`,
            boxShadow: `0 0 24px ${current.glow}, inset 0 0 12px rgba(255, 255, 255, 0.8)`,
            zIndex: 2,
            transition: "all 0.4s ease",
          }}
        />
      </div>

      {/* State Label */}
      <div style={{ marginTop: "1rem", textAlign: "center" }}>
        <span
          style={{
            fontSize: "0.75rem",
            fontWeight: 700,
            letterSpacing: "2.5px",
            color: current.primary,
            textTransform: "uppercase",
            textShadow: `0 0 8px ${current.glow}`,
          }}
        >
          {current.label}
        </span>
        <div style={{ fontSize: "0.65rem", color: "#64748b", marginTop: "2px" }}>
          CORE TELEMETRY: ACTIVE
        </div>
      </div>
    </div>
  );
};
export default CoreOrb;
