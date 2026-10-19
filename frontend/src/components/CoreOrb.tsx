import React from "react";
import { Mic, Volume2 } from "lucide-react";
import { OrbState } from "../types/hud";

interface CoreOrbProps {
  state: OrbState;
  onStateCycle?: () => void;
  isRecording?: boolean;
  micLevel?: number;
  onStartRecording?: () => void;
  onStopRecording?: () => void;
}

export const CoreOrb: React.FC<CoreOrbProps> = ({
  state,
  onStateCycle,
  isRecording = false,
  micLevel = 0,
  onStartRecording,
  onStopRecording,
}) => {
  const stateColorMap: Record<OrbState, { primary: string; secondary: string; label: string; glow: string }> = {
    idle: {
      primary: "#00f0ff",
      secondary: "#007799",
      label: "SYSTEM IDLE",
      glow: "rgba(0, 240, 255, 0.4)",
    },
    listening: {
      primary: "#10b981",
      secondary: "#047857",
      label: "AUDIO CAPTURE ACTIVE",
      glow: "rgba(16, 185, 129, 0.6)",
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
        padding: "1.25rem",
        userSelect: "none",
        position: "relative",
      }}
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
          cursor: onStateCycle ? "pointer" : "default",
        }}
        onClick={onStateCycle}
        title="Click to cycle orb state demo"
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
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          {isRecording ? (
            <Mic size={22} color="#ffffff" />
          ) : state === "speaking" ? (
            <Volume2 size={22} color="#ffffff" />
          ) : null}
        </div>
      </div>

      {/* State Label */}
      <div style={{ marginTop: "0.75rem", textAlign: "center" }}>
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

      {/* Live Audio VU Level Meter (When Mic is Active) */}
      {isRecording && (
        <div
          style={{
            marginTop: "0.5rem",
            width: "120px",
            height: "6px",
            backgroundColor: "rgba(0, 0, 0, 0.5)",
            border: "1px solid rgba(16, 185, 129, 0.4)",
            borderRadius: "3px",
            overflow: "hidden",
          }}
          title={`Audio input level: ${micLevel}%`}
        >
          <div
            style={{
              height: "100%",
              width: `${Math.max(5, micLevel)}%`,
              backgroundColor: micLevel > 75 ? "#ef4444" : "#10b981",
              transition: "width 0.08s ease",
            }}
          />
        </div>
      )}

      {/* Push-to-Talk Quick Control Pill */}
      {onStartRecording && onStopRecording && (
        <div style={{ marginTop: "0.6rem" }}>
          <button
            onMouseDown={onStartRecording}
            onMouseUp={() => onStopRecording()}
            onTouchStart={onStartRecording}
            onTouchEnd={() => onStopRecording()}
            style={{
              backgroundColor: isRecording ? "rgba(16, 185, 129, 0.25)" : "rgba(0, 240, 255, 0.1)",
              border: `1px solid ${isRecording ? "#10b981" : "rgba(0, 240, 255, 0.3)"}`,
              borderRadius: "20px",
              padding: "0.3rem 0.8rem",
              color: isRecording ? "#10b981" : "#00f0ff",
              fontSize: "0.7rem",
              fontWeight: 600,
              letterSpacing: "0.5px",
              cursor: "pointer",
              display: "flex",
              alignItems: "center",
              gap: "0.4rem",
              transition: "all 0.15s ease",
            }}
          >
            <Mic size={12} />
            <span>{isRecording ? "LISTENING (RELEASE TO SEND)" : "HOLD TO TALK"}</span>
          </button>
        </div>
      )}
    </div>
  );
};

export default CoreOrb;
