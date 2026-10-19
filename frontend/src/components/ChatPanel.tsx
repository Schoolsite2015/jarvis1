import React, { useState, useRef, useEffect } from "react";
import ReactMarkdown from "react-markdown";
import { Send, Mic, Square, Terminal } from "lucide-react";
import { ChatMessage } from "../types/hud";

interface ChatPanelProps {
  messages: ChatMessage[];
  onSendMessage: (text: string) => void;
  onMicToggle: () => void;
  isListening: boolean;
  isKillSwitchActive: boolean;
  isStreaming?: boolean;
  onStopGeneration?: () => void;
  activeModel?: string;
}

export const ChatPanel: React.FC<ChatPanelProps> = ({
  messages,
  onSendMessage,
  onMicToggle,
  isListening,
  isKillSwitchActive,
  isStreaming = false,
  onStopGeneration,
  activeModel = "qwen3:0.6b",
}) => {
  const [input, setInput] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, isStreaming]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || isKillSwitchActive) return;
    onSendMessage(input.trim());
    setInput("");
  };

  return (
    <section className="hud-panel p-4 flex-1 flex flex-col justify-between min-h-[380px] font-mono" data-purpose="command-console-stream">
      <div className="reticle-corner reticle-tl" />
      <div className="reticle-corner reticle-br" />

      {/* Terminal Header */}
      <div className="flex items-center justify-between border-b border-cyanGlow/25 pb-2.5 mb-2.5">
        <div className="flex items-center space-x-2.5">
          <Terminal size={17} className="text-cyanGlow" />
          <span className="text-cyanGlow/70 mr-0.5">&gt;_</span>
          <span className="text-cyanGlow font-bold text-sm tracking-wider">
            COMMAND CONSOLE &amp; STREAM
          </span>
          <span className="px-2 py-0.5 rounded bg-cyanGlow/15 text-cyanGlow text-xs border border-cyanGlow/35 font-semibold">
            {activeModel}
          </span>
        </div>
        <div className="flex items-center space-x-2 text-xs text-steelMuted">
          <span className={`inline-block w-2.5 h-2.5 rounded-full ${isStreaming ? "bg-cyanGlow animate-ping" : "bg-hudSuccess shadow-[0_0_8px_#00E6A0]"}`} />
          <span className={isStreaming ? "text-cyanGlow font-bold animate-pulse" : "text-hudSuccess font-medium"}>
            {isStreaming ? `INFERENCE RUNNING [${activeModel}]...` : "READY FOR TACTICAL INPUT"}
          </span>
        </div>
      </div>

      {/* Chat Stream Scroll View */}
      <div ref={scrollRef} className="flex-1 overflow-y-auto space-y-3 pr-2 text-sm max-h-[460px]" id="command-stream-container">
        {/* System Initialized Callout */}
        <div className="p-3 rounded bg-panelDark/95 border border-cyanGlow/30 shadow-[0_0_15px_rgba(0,229,255,0.06)]">
          <div className="flex items-start space-x-3">
            <div className="w-7 h-7 rounded bg-cyanGlow/20 border border-cyanGlow/50 flex items-center justify-center shrink-0 text-cyanGlow font-bold text-xs">
              AI
            </div>
            <div className="space-y-1.5 flex-1">
              <p className="leading-relaxed text-white text-sm">
                <strong className="text-cyanGlow">JARVIS System Initialized.</strong> Tactical cockpit and <strong className="text-heroBlue">Local Speech Stack (Phase 4)</strong> active. All security protocols and tactical telemetry streams are calibrated on local loopback.
              </p>
              <div className="text-xs text-steelMuted flex items-center gap-4">
                <span>127.0.0.1:8000</span>
                <span className="text-hudSuccess font-semibold">● TELEMETRY PASS</span>
                <span className="text-cyanGlow font-medium">MODEL: {activeModel.toUpperCase()}</span>
                <span className="text-emerald-400 font-semibold">[CPU-ONLY]</span>
              </div>
            </div>
          </div>
        </div>

        {/* Dynamic Messages */}
        {messages.map((msg) => {
          const isUser = msg.sender === "user";
          const timeStr = msg.timestamp
            ? new Date(msg.timestamp).toLocaleTimeString()
            : new Date().toLocaleTimeString();

          if (isUser) {
            return (
              <div key={msg.id} className="p-3 rounded bg-black/70 border border-heroBlue/40 ml-10 transition-all">
                <div className="flex items-start space-x-2.5">
                  <span className="text-heroBlue font-bold shrink-0 text-xs mt-0.5">[OPERATOR]:</span>
                  <div className="flex-1">
                    <p className="text-white text-sm leading-relaxed">{msg.text}</p>
                    <div className="text-[11px] text-steelMuted mt-1">{timeStr}</div>
                  </div>
                </div>
              </div>
            );
          }

          // Assistant message
          return (
            <div key={msg.id} className="p-3 rounded bg-panelDark/95 border border-cyanGlow/35 mr-6 transition-all">
              <div className="flex items-start space-x-3">
                <div className="w-7 h-7 rounded bg-cyanGlow/20 border border-cyanGlow/50 flex items-center justify-center shrink-0 text-cyanGlow font-bold text-xs mt-0.5">
                  AI
                </div>
                <div className="space-y-2 flex-1 overflow-hidden">
                  <div className="text-white leading-relaxed markdown-content text-sm">
                    <ReactMarkdown>{msg.text}</ReactMarkdown>
                  </div>

                  {/* Tool execution / telemetry breakdown card */}
                  <div className="p-2 rounded bg-black/60 border border-white/10 text-xs space-y-1">
                    <div className="text-steelMuted font-semibold text-[11px] uppercase tracking-wider flex items-center justify-between">
                      <span>EXECUTION TELEMETRY BREAKDOWN</span>
                      <span className="text-hudSuccess">CODE 200 OK</span>
                    </div>
                    <div className="text-white flex justify-between text-xs font-mono">
                      <span>INFERENCE DURATION: <strong className="text-cyanGlow">0.42s</strong></span>
                      <span>TOKENS PROCESSED: <strong className="text-cyanGlow">128 tok</strong></span>
                      <span>THROUGHPUT: <strong className="text-cyanGlow">32.4 tok/s</strong></span>
                    </div>
                  </div>

                  <div className="flex justify-between items-center text-xs text-steelMuted pt-1 border-t border-white/5">
                    <span>{timeStr}</span>
                    <span className="text-cyanGlow font-medium">DISPATCH: 22ms</span>
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Interactive Bottom Command Bar */}
      <div className="mt-3.5 pt-2.5 border-t border-cyanGlow/25">
        <form onSubmit={handleSubmit} className="flex items-center space-x-2.5" id="console-form">
          {/* Mic Toggle Button */}
          <button
            type="button"
            onClick={onMicToggle}
            className={`p-2.5 rounded transition flex items-center justify-center cursor-pointer ${
              isListening
                ? "bg-cyanGlow text-black shadow-[0_0_18px_#00E5FF]"
                : "bg-black/70 border border-cyanGlow/40 text-cyanGlow hover:bg-cyanGlow/20"
            }`}
            title="Toggle Push-to-Talk / Voice Recognition"
          >
            <Mic size={18} />
          </button>

          {/* Text Input */}
          <div className="relative flex-1">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={isKillSwitchActive}
              placeholder="Enter command or message..."
              autoComplete="off"
              className="w-full bg-black/80 border border-cyanGlow/35 rounded py-2.5 pl-3.5 pr-9 text-white font-mono text-sm placeholder-steelMuted/60 focus:outline-none focus:border-cyanGlow focus:ring-1 focus:ring-cyanGlow disabled:opacity-50"
            />
            <span className="absolute right-3 top-3 text-steelMuted text-xs font-mono">↵</span>
          </div>

          {/* Transmit / Send button */}
          {isStreaming ? (
            <button
              type="button"
              onClick={onStopGeneration}
              className="px-4 py-2.5 bg-crimsonCore text-white font-bold font-mono text-xs rounded hover:opacity-90 transition shadow-[0_0_12px_rgba(255,48,72,0.4)] flex items-center gap-1.5 shrink-0 cursor-pointer"
            >
              <Square size={14} />
              <span>STOP</span>
            </button>
          ) : (
            <button
              type="submit"
              disabled={isKillSwitchActive || !input.trim()}
              className="px-4 py-2.5 bg-gradient-to-r from-heroBlue to-cyanGlow text-black font-bold font-mono text-xs rounded hover:opacity-90 transition shadow-[0_0_14px_rgba(0,229,255,0.4)] flex items-center gap-1.5 shrink-0 disabled:opacity-40 cursor-pointer"
            >
              <span>SEND</span>
              <Send size={14} />
            </button>
          )}
        </form>
      </div>
    </section>
  );
};
