import React from "react";

interface TacticalRadarProps {
  onQuickAction: (actionText: string) => void;
  activeModel?: string;
  onSelectModel?: (model: string) => void;
  installedModels?: string[];
  latencyMs?: number;
}

export const TacticalRadar: React.FC<TacticalRadarProps> = ({
  onQuickAction,
  activeModel = "qwen3:0.6b",
  onSelectModel,
  installedModels = [],
  latencyMs = 24,
}) => {
  const handleModelSwap = () => {
    if (!onSelectModel) return;
    const models = installedModels.length > 0 ? installedModels : ["qwen3:0.6b", "dolphin3:8b"];
    const currentIdx = models.indexOf(activeModel);
    const nextIdx = (currentIdx + 1) % models.length;
    onSelectModel(models[nextIdx]);
    onQuickAction(`Swapped local model to ${models[nextIdx]}`);
  };

  return (
    <section className="hud-panel p-3.5 flex flex-col font-mono" data-purpose="holographic-tactical-hud">
      <div className="reticle-corner reticle-tl" />
      <div className="reticle-corner reticle-br" />

      {/* Radar Viewfinder Header */}
      <div className="flex items-center justify-between border-b border-cyanGlow/25 pb-2 mb-2">
        <div className="flex items-center space-x-2">
          <span className="text-cyanGlow text-sm font-bold tracking-widest flex items-center gap-2">
            <span className="w-2.5 h-2.5 rounded-full bg-cyanGlow animate-ping" />
            TACTICAL RADAR // ORBITAL ALIGNMENT MATRIX
          </span>
        </div>
        <div className="flex items-center space-x-4 text-xs text-steelMuted">
          <span>GRID: <strong className="text-white">MK-85</strong></span>
          <span>SAT_LINK: <strong className="text-cyanGlow">LINKED (LOOPBACK)</strong></span>
          <span>LATENCY: <strong className="text-hudSuccess">{latencyMs}ms</strong></span>
        </div>
      </div>

      {/* Viewfinder Visual Display (Technical Wireframe) */}
      <div className="relative w-full h-44 bg-black/65 rounded border border-cyanGlow/20 overflow-hidden flex items-center justify-center">
        {/* Tactical crosshair coordinate grid overlay */}
        <div className="absolute inset-0 bg-[radial-gradient(#00E5FF_1px,transparent_1px)] [background-size:16px_16px] opacity-25" />

        {/* Radar Sweep Ring System */}
        <svg className="absolute inset-0 w-full h-full text-cyanGlow/35" viewBox="0 0 600 200">
          <line stroke="#00E5FF" strokeDasharray="4 4" strokeWidth="1" x1="50" x2="250" y1="100" y2="100" />
          <line stroke="#00E5FF" strokeDasharray="4 4" strokeWidth="1" x1="350" x2="550" y1="100" y2="100" />
          <line stroke="#00E5FF" strokeDasharray="4 4" strokeWidth="1" x1="300" x2="300" y1="20" y2="180" />
          {/* Angular flight brackets */}
          <polygon fill="none" opacity="0.8" points="260,70 300,50 340,70" stroke="#0878F9" strokeWidth="1.8" />
          <polygon fill="none" opacity="0.7" points="260,130 300,150 340,130" stroke="#FF3048" strokeWidth="1.8" />
          {/* Outer Range Circles */}
          <circle cx="300" cy="100" fill="none" opacity="0.35" r="75" stroke="#00E5FF" strokeDasharray="6 3" strokeWidth="1" />
          <circle cx="300" cy="100" fill="none" opacity="0.6" r="45" stroke="#00E5FF" strokeWidth="1.4" />
          {/* Pitch ladder markings */}
          <path d="M 285 85 L 315 85 M 290 70 L 310 70 M 285 115 L 315 115 M 290 130 L 310 130" stroke="#00E5FF" strokeWidth="1" />
        </svg>

        {/* Left Target HUD Widget */}
        <div className="absolute left-4 top-3 text-xs space-y-1">
          <div className="text-cyanGlow font-bold">TARGET: LOCAL_HOST</div>
          <div className="text-steelMuted">VECTOR: 342.8° / +12.4°</div>
          <div className="text-steelMuted">RESOLVE: 1920x1080 FHD</div>
          <div className="text-hudSuccess font-semibold">STATUS: SYNCHRONIZED</div>
        </div>

        {/* Center Armor Hologram Wireframe */}
        <div className="z-10 flex flex-col items-center">
          <svg className="w-20 h-20 text-cyanGlow filter drop-shadow-[0_0_12px_#00E5FF]" fill="none" stroke="currentColor" viewBox="0 0 100 100">
            {/* Helmet & Facet Blueprint Lines */}
            <path className="animate-pulse" d="M30,30 L50,15 L70,30 L75,55 L65,85 L50,92 L35,85 L25,55 Z" strokeDasharray="50" strokeWidth="1.8" />
            <line stroke="#00E5FF" strokeWidth="3" x1="38" x2="46" y1="48" y2="48" />
            <line stroke="#00E5FF" strokeWidth="3" x1="54" x2="62" y1="48" y2="48" />
            <path d="M45,60 L50,64 L55,60" stroke="#FF3048" strokeWidth="2" />
            <circle cx="50" cy="74" fill="#00E5FF" r="3.5" />
          </svg>
          <span className="text-[10px] tracking-widest text-cyanGlow font-bold mt-1">
            MARK-LXXXV TACTICAL AVATAR
          </span>
        </div>

        {/* Right Quantum Logic Ring Gauge */}
        <div className="absolute right-4 top-3 text-right text-xs space-y-1">
          <div className="text-cyanGlow font-bold">QUANTUM LOGIC: NOMINAL</div>
          <div className="text-steelMuted">INFERENCE BUFFER: 99.8%</div>
          <div className="text-steelMuted">CORE TEMP: 34.2°C</div>
          <div className="text-cyanGlow font-semibold">SECURITY: ALPHA (BALANCED)</div>
        </div>
      </div>

      {/* Technical Action Trigger Chips */}
      <div className="grid grid-cols-4 gap-2.5 mt-2.5 font-mono">
        <button
          onClick={() => onQuickAction("Run full system integrity diagnostics")}
          className="p-2 rounded bg-black/50 border border-cyanGlow/25 hover:border-cyanGlow hover:text-cyanGlow text-xs text-steelMuted text-center transition cursor-pointer font-semibold shadow-sm"
        >
          [ RUN DIAGNOSTICS ]
        </button>
        <button
          onClick={() => onQuickAction("Purge active memory buffer cache")}
          className="p-2 rounded bg-black/50 border border-cyanGlow/25 hover:border-cyanGlow hover:text-cyanGlow text-xs text-steelMuted text-center transition cursor-pointer font-semibold shadow-sm"
        >
          [ PURGE MEMORY ]
        </button>
        <button
          onClick={handleModelSwap}
          className="p-2 rounded bg-black/50 border border-cyanGlow/25 hover:border-cyanGlow hover:text-cyanGlow text-xs text-steelMuted text-center transition cursor-pointer font-semibold shadow-sm"
        >
          [ OLLAMA SWAP ]
        </button>
        <button
          onClick={() => onQuickAction("Export real-time security audit trail")}
          className="p-2 rounded bg-black/50 border border-cyanGlow/25 hover:border-cyanGlow hover:text-cyanGlow text-xs text-steelMuted text-center transition cursor-pointer font-semibold shadow-sm"
        >
          [ EXPORT AUDIT ]
        </button>
      </div>
    </section>
  );
};
