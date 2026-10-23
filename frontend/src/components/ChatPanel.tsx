import React, { useState, useRef, useEffect } from "react";
import ReactMarkdown from "react-markdown";
import { Send, Mic, Square, Bot, User } from "lucide-react";
import { ChatMessage, OrbState } from "../types/hud";

interface ChatPanelProps {
  messages: ChatMessage[];
  onSendMessage: (text: string) => void;
  onMicToggle: () => void;
  isListening: boolean;
  isKillSwitchActive: boolean;
  isStreaming?: boolean;
  onStopGeneration?: () => void;
  activeModel?: string;
  orbState?: OrbState;
}

export const ChatPanel: React.FC<ChatPanelProps> = ({
  messages,
  onSendMessage,
  onMicToggle,
  isListening,
  isKillSwitchActive,
  isStreaming = false,
  onStopGeneration,
  activeModel = "llama3.2:3b",
  orbState = "idle",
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

  const getOrbColor = (state: OrbState) => {
    switch (state) {
      case "listening":
        return "bg-emerald-400 shadow-[0_0_12px_#10b981] animate-pulse";
      case "thinking":
        return "bg-purple-400 shadow-[0_0_12px_#c084fc] animate-pulse";
      case "speaking":
        return "bg-heroBlue shadow-[0_0_12px_#0878F9] animate-pulse";
      case "error":
        return "bg-crimsonCore shadow-[0_0_12px_#FF3048] animate-pulse";
      case "idle":
      default:
        return "bg-cyanGlow shadow-[0_0_8px_#00E5FF]";
    }
  };

  return (
    <section
      className="flex-1 flex flex-col justify-between font-mono bg-panelDark/80 rounded-lg border border-cyanGlow/25 overflow-hidden p-4 min-h-0"
      data-purpose="command-console-stream"
      aria-label="JARVIS Conversation Stream"
    >
      {/* Messages Scroll Area */}
      <div
        ref={scrollRef}
        tabIndex={0}
        role="region"
        aria-label="Messages stream"
        className="flex-1 overflow-y-auto space-y-4 pr-2 text-sm focus:outline-none"
        id="command-stream-container"
      >
        {messages.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full text-center p-8 space-y-3">
            <div className="p-3 rounded-full bg-cyanGlow/10 border border-cyanGlow/30 text-cyanGlow">
              <Bot size={28} />
            </div>
            <h3 className="text-base font-bold text-white tracking-wide">
              JARVIS Operational Core
            </h3>
            <p className="text-xs text-steelMuted max-w-md leading-relaxed">
              Ask questions, set reminders, schedule routines, run research, or manage student deadlines.
              All inference executes locally on this CPU machine.
            </p>
          </div>
        ) : (
          messages.map((msg) => {
            const isUser = msg.sender === "user";
            const timeStr = msg.timestamp
              ? new Date(msg.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
              : new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

            if (isUser) {
              return (
                <div key={msg.id} className="flex justify-end ml-12">
                  <div className="max-w-[85%] rounded-lg bg-heroBlue/20 border border-heroBlue/40 p-3 space-y-1">
                    <div className="flex items-center gap-1.5 text-xs text-sky-300 font-bold">
                      <User size={13} />
                      <span>YOU</span>
                    </div>
                    <p className="text-white text-sm leading-relaxed whitespace-pre-wrap">{msg.text}</p>
                    <div className="text-[10px] text-slate-300 text-right">{timeStr}</div>
                  </div>
                </div>
              );
            }

            // Assistant Message
            return (
              <div key={msg.id} className="flex justify-start mr-12">
                <div className="max-w-[90%] rounded-lg bg-black/60 border border-cyanGlow/30 p-3.5 space-y-2">
                  <div className="flex items-center justify-between border-b border-white/5 pb-1.5">
                    <div className="flex items-center gap-1.5 text-xs text-cyanGlow font-bold">
                      <Bot size={14} />
                      <span>JARVIS</span>
                      <span className="text-[10px] px-1.5 py-0.2 rounded bg-cyanGlow/10 border border-cyanGlow/25 text-cyanGlow font-normal">
                        {activeModel}
                      </span>
                    </div>
                    <span className="text-[10px] text-steelMuted">{timeStr}</span>
                  </div>
                  <div className="text-white text-sm leading-relaxed markdown-content">
                    <ReactMarkdown>{msg.text}</ReactMarkdown>
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* Input Row at Bottom */}
      <div className="pt-3 border-t border-cyanGlow/20 mt-2">
        <form onSubmit={handleSubmit} className="flex items-center gap-2.5" id="console-form">
          {/* Small Status Orb Indicator */}
          <div
            role="status"
            className="flex items-center justify-center p-2 rounded-md bg-black/60 border border-cyanGlow/30 shrink-0"
            title={`JARVIS Status: ${orbState.toUpperCase()}`}
            aria-label={`JARVIS Status: ${orbState}`}
          >
            <span className={`w-3 h-3 rounded-full ${getOrbColor(orbState)}`} />
          </div>

          {/* Mic Toggle Button */}
          <button
            type="button"
            onClick={onMicToggle}
            className={`p-2.5 rounded-md transition flex items-center justify-center shrink-0 cursor-pointer ${
              isListening
                ? "bg-hudSuccess text-black shadow-[0_0_15px_#00E6A0]"
                : "bg-black/60 border border-cyanGlow/35 text-cyanGlow hover:bg-cyanGlow/15"
            }`}
            title="Push to Talk / Toggle Voice"
            aria-label="Toggle Microphone"
          >
            <Mic size={17} />
          </button>

          {/* Message Input */}
          <div className="relative flex-1">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={isKillSwitchActive}
              placeholder="Message JARVIS or enter directive... (Enter to send)"
              aria-label="Message JARVIS or enter directive"
              autoComplete="off"
              className="w-full bg-black/70 border border-cyanGlow/35 rounded-md py-2.5 pl-3.5 pr-8 text-white font-mono text-sm placeholder-steelMuted/60 focus:outline-none focus:border-cyanGlow focus:ring-1 focus:ring-cyanGlow disabled:opacity-50"
            />
            <span className="absolute right-3 top-3 text-steelMuted text-xs font-mono" aria-hidden="true">↵</span>
          </div>

          {/* Stop / Send Button */}
          {isStreaming ? (
            <button
              type="button"
              onClick={onStopGeneration}
              className="px-4 py-2.5 bg-crimsonCore text-white font-bold font-mono text-xs rounded-md hover:opacity-90 transition shadow-[0_0_12px_rgba(255,48,72,0.4)] flex items-center gap-1.5 shrink-0 cursor-pointer"
            >
              <Square size={14} />
              <span>STOP</span>
            </button>
          ) : (
            <button
              type="submit"
              disabled={isKillSwitchActive || !input.trim()}
              className="px-4 py-2.5 bg-gradient-to-r from-heroBlue to-cyanGlow text-black font-bold font-mono text-xs rounded-md hover:opacity-90 transition shadow-[0_0_14px_rgba(0,229,255,0.4)] flex items-center gap-1.5 shrink-0 disabled:opacity-40 cursor-pointer"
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
