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
  const stateColorMap: Record<OrbState, { primary: string; secondary: string; label: string; badge: string }> = {
    idle: {
      primary: "#00E5FF",
      secondary: "#0878F9",
      label: "SYSTEM IDLE",
      badge: "IDLE (NOMINAL)",
    },
    listening: {
      primary: "#00E6A0",
      secondary: "#047857",
      label: "AUDIO CAPTURE ACTIVE",
      badge: "LISTENING (MIC ACTIVE)",
    },
    thinking: {
      primary: "#8b5cf6",
      secondary: "#5b21b6",
      label: "NEURAL PROCESSING",
      badge: "INFERENCE RUNNING",
    },
    speaking: {
      primary: "#0878F9",
      secondary: "#00E5FF",
      label: "TRANSMITTING AUDIO",
      badge: "SYNTHESIS ACTIVE",
    },
    error: {
      primary: "#FF3048",
      secondary: "#991b1b",
      label: "KILL SWITCH / HALTED",
      badge: "HALTED (OVERRIDE)",
    },
  };

  const current = stateColorMap[state];

  // Dynamic bar height based on micLevel (0-100) or simulated subtle rhythm
  const getBarHeight = (multiplier: number) => {
    if (isRecording && micLevel > 0) {
      return `${Math.max(6, Math.min(26, Math.round((micLevel / 100) * 26 * multiplier)))}px`;
    }
    return undefined;
  };

  return (
    <div
      className="hud-panel p-4 flex flex-col items-center select-none"
      role="region"
      aria-label={`Core Orb Status: ${current.label}`}
    >
      <div className="reticle-corner reticle-tl" />
      <div className="reticle-corner reticle-br" />

      {/* Module Header */}
      <div className="w-full flex items-center justify-between border-b border-cyanGlow/25 pb-2.5 mb-2 font-mono">
        <span className="text-sm font-bold tracking-widest text-cyanGlow flex items-center gap-2">
          <span className="inline-block w-2.5 h-2.5 rounded-full bg-cyanGlow shadow-[0_0_8px_#00E5FF]" />
          ARC TELEMETRY // CORE MARK-85
        </span>
        <span className="text-xs px-2 py-0.5 rounded bg-emerald-500/15 border border-emerald-500/30 text-hudSuccess font-semibold">
          STABLE
        </span>
      </div>

      {/* Arc Reactor Concentric Holographic Visualizer */}
      <div
        className="relative w-56 h-56 my-2 flex items-center justify-center cursor-pointer group"
        onClick={onStateCycle}
        title="Click to cycle orb state for testing"
      >
        {/* Outer Degree Markings & Tech Ring */}
        <svg className="absolute inset-0 w-full h-full text-cyanGlow/30 animate-spin-gears" viewBox="0 0 200 200">
          <circle cx="100" cy="100" fill="none" r="94" stroke="currentColor" strokeDasharray="2 6" strokeWidth="1" />
          <circle cx="100" cy="100" fill="none" r="88" stroke="currentColor" strokeDasharray="40 10 15 10" strokeWidth="1.5" />
          <text fill="#00E5FF" fontFamily="monospace" fontSize="7" fontWeight="bold" x="95" y="14">000°</text>
          <text fill="#00E5FF" fontFamily="monospace" fontSize="7" fontWeight="bold" x="180" y="103">090°</text>
          <text fill="#00E5FF" fontFamily="monospace" fontSize="7" fontWeight="bold" x="95" y="194">180°</text>
          <text fill="#00E5FF" fontFamily="monospace" fontSize="7" fontWeight="bold" x="6" y="103">270°</text>
        </svg>

        {/* Middle Segmented Rotating Armor Facets */}
        <svg className="absolute inset-2 w-[85%] h-[85%] text-heroBlue/70 animate-spin-reverse" viewBox="0 0 160 160">
          <polygon fill="none" opacity="0.65" points="80,10 120,30 145,70 135,115 100,145 60,145 25,115 15,70 40,30" stroke="#0878F9" strokeWidth="1.8" />
          <circle cx="80" cy="80" fill="none" opacity="0.8" r="64" stroke="#00E5FF" strokeDasharray="8 8" strokeWidth="2" />
          <path d="M 80,20 A 60,60 0 0 1 140,80" fill="none" stroke="#00E5FF" strokeDasharray="12 4" strokeWidth="3" />
          <path d="M 80,140 A 60,60 0 0 1 20,80" fill="none" stroke="#FF3048" strokeDasharray="8 6" strokeWidth="3" />
        </svg>

        {/* Inner High-Speed Cyan Ring */}
        <svg className="absolute inset-6 w-[70%] h-[70%] text-cyanGlow animate-spin-slow" viewBox="0 0 120 120">
          <circle cx="60" cy="60" fill="none" r="48" stroke="rgba(0, 229, 255, 0.4)" strokeWidth="3" />
          <circle cx="60" cy="60" fill="none" r="42" stroke="#00E5FF" strokeDasharray="32 16" strokeWidth="2.2" />
          <polygon fill="none" opacity="0.75" points="60,28 85,74 35,74" stroke="#00E5FF" strokeWidth="1.8" />
        </svg>

        {/* Glowing Central Photon Orb with Stark Crimson Ring */}
        <div className="relative w-20 h-20 rounded-full flex items-center justify-center animate-core-pulse">
          <div className="absolute inset-0 rounded-full border border-crimsonCore/80 shadow-[0_0_20px_#FF3048]" />
          <div className="w-14 h-14 rounded-full bg-gradient-to-tr from-cyanGlow via-heroBlue to-white shadow-[0_0_28px_#00E5FF] flex items-center justify-center">
            <div className="w-8 h-8 rounded-full bg-white/95 shadow-[0_0_14px_#ffffff] flex items-center justify-center">
              <span className="text-[11px] font-black font-mono text-black">AI</span>
            </div>
          </div>
        </div>
      </div>

      {/* Main State Label (Matches App.test.tsx expectations) */}
      <div className="text-center my-1">
        <span className="text-sm font-bold tracking-wider font-mono text-cyanGlow">
          {current.label}
        </span>
      </div>

      {/* Reactor State Badges */}
      <div className="w-full flex items-center justify-center gap-2 my-1.5 font-mono">
        <span
          className={`px-2.5 py-1 rounded text-xs font-bold border ${
            state === "idle"
              ? "bg-cyanGlow/20 text-cyanGlow border-cyanGlow/40 shadow-[0_0_10px_rgba(0,229,255,0.3)]"
              : "bg-black/50 text-steelMuted border-white/10"
          }`}
        >
          {state === "idle" ? "IDLE (NOMINAL)" : "IDLE"}
        </span>
        <span
          className={`px-2.5 py-1 rounded text-xs font-bold border ${
            state === "listening"
              ? "bg-emerald-500/20 text-hudSuccess border-emerald-500/40 shadow-[0_0_10px_rgba(0,230,160,0.3)]"
              : "bg-black/50 text-steelMuted border-white/10"
          }`}
        >
          LISTENING
        </span>
        <span
          className={`px-2.5 py-1 rounded text-xs font-bold border ${
            state === "thinking"
              ? "bg-purple-500/20 text-purple-300 border-purple-500/40 shadow-[0_0_10px_rgba(139,92,246,0.3)]"
              : "bg-black/50 text-steelMuted border-white/10"
          }`}
        >
          INFERENCE
        </span>
      </div>

      {/* Core Output Grid Metrics */}
      <div className="w-full grid grid-cols-3 gap-2 mt-2 text-center font-mono border-t border-cyanGlow/20 pt-2.5">
        <div className="bg-black/50 p-2 rounded border border-white/10">
          <div className="text-xs text-steelMuted uppercase">OUTPUT</div>
          <div className="text-sm text-cyanGlow font-bold">99.4%</div>
        </div>
        <div className="bg-black/50 p-2 rounded border border-white/10">
          <div className="text-xs text-steelMuted uppercase">FREQ</div>
          <div className="text-sm text-white font-bold">432.18 MHz</div>
        </div>
        <div className="bg-black/50 p-2 rounded border border-white/10">
          <div className="text-xs text-steelMuted uppercase">TEMP</div>
          <div className="text-sm text-hudWarning font-bold">34.2°C</div>
        </div>
      </div>

      {/* Live Audio Waveform & Push-to-Talk Controls */}
      <div className="w-full mt-3 p-2.5 bg-black/60 rounded border border-cyanGlow/25 flex flex-col gap-2">
        <div className="flex items-center justify-between">
          <span className="text-xs font-mono text-steelMuted flex items-center gap-1.5 font-medium">
            <Volume2 size={13} className="text-cyanGlow" />
            VOICE SYNTH VOWEL WAVE:
          </span>
          <div className="flex items-end space-x-1.5 h-6" id="vocal-waveform">
            <span
              className="w-1.5 bg-cyanGlow audio-bar rounded-sm"
              style={{
                height: getBarHeight(1.1) || undefined,
                animationPlayState: isRecording || state === "speaking" ? "running" : "paused",
                animationDelay: "0.1s",
              }}
            />
            <span
              className="w-1.5 bg-cyanGlow audio-bar rounded-sm"
              style={{
                height: getBarHeight(1.4) || undefined,
                animationPlayState: isRecording || state === "speaking" ? "running" : "paused",
                animationDelay: "0.3s",
              }}
            />
            <span
              className="w-1.5 bg-heroBlue audio-bar rounded-sm"
              style={{
                height: getBarHeight(1.8) || undefined,
                animationPlayState: isRecording || state === "speaking" ? "running" : "paused",
                animationDelay: "0.5s",
              }}
            />
            <span
              className="w-1.5 bg-cyanGlow audio-bar rounded-sm"
              style={{
                height: getBarHeight(1.3) || undefined,
                animationPlayState: isRecording || state === "speaking" ? "running" : "paused",
                animationDelay: "0.2s",
              }}
            />
            <span
              className="w-1.5 bg-crimsonCore audio-bar rounded-sm"
              style={{
                height: getBarHeight(2.0) || undefined,
                animationPlayState: isRecording || state === "speaking" ? "running" : "paused",
                animationDelay: "0.6s",
              }}
            />
            <span
              className="w-1.5 bg-cyanGlow audio-bar rounded-sm"
              style={{
                height: getBarHeight(1.5) || undefined,
                animationPlayState: isRecording || state === "speaking" ? "running" : "paused",
                animationDelay: "0.4s",
              }}
            />
            <span
              className="w-1.5 bg-heroBlue audio-bar rounded-sm"
              style={{
                height: getBarHeight(1.2) || undefined,
                animationPlayState: isRecording || state === "speaking" ? "running" : "paused",
                animationDelay: "0.15s",
              }}
            />
          </div>
        </div>

        {/* Hold to talk button */}
        <button
          onMouseDown={onStartRecording}
          onMouseUp={onStopRecording}
          onTouchStart={onStartRecording}
          onTouchEnd={onStopRecording}
          className={`w-full py-2 px-3 rounded text-xs font-mono font-bold flex items-center justify-center gap-2 transition-all cursor-pointer ${
            isRecording
              ? "bg-crimsonCore text-white border border-crimsonCore shadow-[0_0_15px_#FF3048]"
              : "bg-cyanGlow/15 text-cyanGlow border border-cyanGlow/40 hover:bg-cyanGlow/25 hover:border-cyanGlow"
          }`}
          title="Press and hold to speak into local faster-whisper STT"
        >
          <Mic size={15} className={isRecording ? "animate-pulse" : ""} />
          <span>{isRecording ? "RELEASE TO TRANSMIT AUDIO" : "HOLD TO TALK"}</span>
        </button>
      </div>
    </div>
  );
};
