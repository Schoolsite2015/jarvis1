import React, { useState, useRef, useEffect } from "react";
import ReactMarkdown from "react-markdown";
import { ArrowUp, Mic, Square, AudioLines } from "lucide-react";
import { ChatMessage, DeviceTaskStatus, OrbState } from "../types/hud";
import { Keycap } from "./ui";
import { formatKolkataAbsolute } from "../utils/format";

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
  deviceTask?: DeviceTaskStatus | null;
}

export const ChatPanel: React.FC<ChatPanelProps> = ({
  messages,
  onSendMessage,
  onMicToggle,
  isListening,
  isKillSwitchActive,
  isStreaming = false,
  onStopGeneration,
  activeModel = "unavailable",
  orbState = "idle",
  deviceTask,
}) => {
  const [input, setInput] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
  }, [messages, isStreaming]);

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!input.trim() || isKillSwitchActive || isStreaming) return;
    onSendMessage(input.trim());
    setInput("");
  };

  const statusDotCls = isKillSwitchActive || orbState === "error"
    ? "bg-danger"
    : orbState === "listening" || orbState === "speaking" || orbState === "thinking"
    ? "bg-warning"
    : "bg-success";

  return (
    <section
      className="flex-1 flex flex-col rounded-[18px] bg-surface-1 border border-line overflow-hidden min-h-0"
      data-purpose="command-console-stream"
      aria-label="JARVIS Conversation Stream"
    >
      {/* Heading */}
      <div className="flex items-center justify-between px-4 py-2.5 border-b border-line shrink-0">
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-semibold text-text leading-none">Conversation</h3>
          <span className="text-xs text-text-3">Local stream</span>
        </div>
        <span
          className="inline-flex items-center gap-1.5 text-xs text-text-2"
          role="status"
          aria-label={`JARVIS Status: ${orbState}`}
        >
          <span className={`w-2 h-2 rounded-full ${statusDotCls}`} />
          {isKillSwitchActive ? "Paused" : orbState.charAt(0).toUpperCase() + orbState.slice(1)}
        </span>
      </div>

      {/* Device task banner */}
      {deviceTask && (
        <div
          className="flex items-center gap-3 px-4 py-2 border-b border-line bg-surface-2 text-xs text-text-2"
          role="status"
          aria-label="Device task status"
        >
          <strong className="text-text font-semibold">
            {deviceTask.device === "android"
              ? "Phone"
              : deviceTask.device === "pc"
              ? "PC"
              : deviceTask.device === "all"
              ? "All devices"
              : "Select device"}
          </strong>
          <span>
            {deviceTask.status.replace(/_/g, " ")}
            {deviceTask.duplicate ? " · duplicate suppressed" : ""}
          </span>
          <code className="font-mono text-text-3" title={deviceTask.task_id}>
            Task {deviceTask.task_id.slice(0, 8)}
          </code>
          {deviceTask.message && <span className="text-text-3 truncate">{deviceTask.message}</span>}
        </div>
      )}

      {/* Messages */}
      <div
        ref={scrollRef}
        tabIndex={0}
        role="log"
        aria-label="Messages stream"
        className="flex-1 overflow-y-auto px-4 py-3 space-y-3 min-h-0"
        id="command-stream-container"
        aria-live="polite"
      >
        {messages.length === 0 ? (
          <div className="flex flex-col items-center justify-center gap-2.5 py-6 text-text-3">
            <div className="w-10 h-10 rounded-full bg-surface-2 border border-line flex items-center justify-center text-text-2">
              <AudioLines size={20} />
            </div>
            <div className="text-center space-y-1">
              <h4 className="text-[15px] font-semibold text-text">What would you like to do?</h4>
              <p className="text-[13px] text-text-2 leading-5 max-w-sm">
                Ask a question, open an approved app, or check your computer. Tap the microphone to
                speak, or type a message below.
              </p>
            </div>
          </div>
        ) : (
          messages.map((message) => (
            <article
              key={message.id}
              className={`flex flex-col gap-1 ${message.sender === "user" ? "items-end" : "items-start"}`}
            >
              <div className="flex items-center gap-2 text-xs text-text-3">
                <span className="font-medium text-text-2">
                  {message.sender === "user" ? "You" : message.sender === "system" ? "System" : "JARVIS"}
                </span>
                <time>{formatKolkataAbsolute(message.timestamp)}</time>
              </div>
              <div
                className={`max-w-[85%] rounded-[14px] px-3.5 py-2.5 text-sm leading-relaxed ${
                  message.sender === "user"
                    ? "bg-accent text-accent-ink rounded-br-sm"
                    : "bg-surface-2 border border-line text-text rounded-bl-sm"
                }`}
              >
                <div className="markdown-content">
                  {message.sender === "user" ? (
                    <p className="whitespace-pre-wrap">{message.text}</p>
                  ) : (
                    <ReactMarkdown
                      components={{
                        a: ({ children, ...props }) => (
                          <a {...props} target="_blank" rel="noreferrer noopener">
                            {children}
                          </a>
                        ),
                      }}
                    >
                      {message.text}
                    </ReactMarkdown>
                  )}
                  {message.isStreaming && (
                    <span className="inline-block w-[6px] h-[15px] bg-text ml-0.5 animate-pulse rounded-sm" />
                  )}
                </div>
              </div>
            </article>
          ))
        )}
      </div>

      {/* Composer */}
      <div className="border-t border-line bg-surface-2/40 shrink-0">
        {isListening && (
          <div className="flex items-center gap-2 px-4 py-2 bg-danger-soft text-danger text-xs" role="status">
            <span className="w-2 h-2 rounded-full bg-danger animate-pulse" />
            Microphone on · tap again to transcribe and send
            <button
              type="button"
              onClick={onMicToggle}
              className="ml-auto text-xs font-medium text-text underline underline-offset-2 cursor-pointer"
            >
              Finish recording
            </button>
          </div>
        )}

        <form onSubmit={handleSubmit} id="console-form" className="flex items-center gap-2 px-3 py-2">
          <button
            type="button"
            onClick={onMicToggle}
            disabled={isKillSwitchActive}
            className={`shrink-0 h-9 w-9 rounded-[10px] flex items-center justify-center transition-colors cursor-pointer disabled:opacity-40 focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--focus)] ${
              isListening
                ? "bg-danger text-white"
                : "text-text-2 hover:text-text hover:bg-surface-2"
            }`}
            title="Tap to record; tap again to send"
            aria-label="Toggle Microphone"
            aria-pressed={isListening}
          >
            <Mic size={18} />
          </button>

          <input
            type="text"
            value={input}
            onChange={(event) => setInput(event.target.value)}
            disabled={isKillSwitchActive}
            placeholder="Message JARVIS or enter directive..."
            aria-label="Message JARVIS or enter directive"
            autoComplete="off"
            className="flex-1 bg-transparent text-sm text-text placeholder:text-text-3 outline-none disabled:opacity-40"
          />

          {isStreaming ? (
            <button
              type="button"
              className="shrink-0 h-9 w-9 rounded-[10px] bg-danger text-white hover:opacity-90 transition-opacity flex items-center justify-center cursor-pointer"
              onClick={onStopGeneration}
              aria-label="Stop response"
            >
              <Square size={16} />
            </button>
          ) : (
            <button
              type="submit"
              className="shrink-0 h-9 w-9 rounded-[10px] bg-[var(--btn-primary-bg)] text-[var(--btn-primary-ink)] hover:opacity-90 transition-opacity flex items-center justify-center disabled:opacity-30 cursor-pointer"
              disabled={isKillSwitchActive || !input.trim()}
              aria-label="Send message"
            >
              <ArrowUp size={18} />
            </button>
          )}
        </form>

        <div className="flex items-center justify-between px-4 pb-2 text-xs text-text-3">
          <span className="inline-flex items-center gap-1.5">
            <span className={`w-1.5 h-1.5 rounded-full ${activeModel === "unavailable" ? "bg-warning" : "bg-success"}`} />
            {activeModel === "unavailable" ? "Local AI unavailable" : `Local processing · ${activeModel}`}
          </span>
          <span className="inline-flex items-center gap-1">
            <Keycap>Enter</Keycap> to send
          </span>
        </div>
      </div>
    </section>
  );
};
