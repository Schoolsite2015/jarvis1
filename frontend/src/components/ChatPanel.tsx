import React, { useState, useRef, useEffect } from "react";
import ReactMarkdown from "react-markdown";
import { Send, Mic, Bot, User, Terminal, Square } from "lucide-react";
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
  activeModel,
}) => {
  const [input, setInput] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || isKillSwitchActive) return;
    onSendMessage(input.trim());
    setInput("");
  };

  return (
    <div
      className="hud-panel"
      style={{
        display: "flex",
        flexDirection: "column",
        height: "100%",
        minHeight: "420px",
        overflow: "hidden",
      }}
    >
      {/* Panel Header */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          padding: "0.75rem 1.25rem",
          borderBottom: "1px solid rgba(0, 240, 255, 0.15)",
          backgroundColor: "rgba(10, 14, 23, 0.5)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
          <Terminal size={16} color="#00f0ff" />
          <span style={{ fontSize: "0.85rem", fontWeight: 700, letterSpacing: "1px", color: "#e2e8f0" }}>
            COMMAND CONSOLE & STREAM
          </span>
          {activeModel && (
            <span
              style={{
                fontSize: "0.7rem",
                padding: "0.15rem 0.45rem",
                borderRadius: "4px",
                backgroundColor: "rgba(0, 240, 255, 0.12)",
                border: "1px solid rgba(0, 240, 255, 0.35)",
                color: "#00f0ff",
                fontFamily: "var(--font-mono, monospace)",
              }}
            >
              {activeModel}
            </span>
          )}
        </div>
        <span style={{ fontSize: "0.7rem", color: "#64748b" }}>
          {messages.length} ENTRIES
        </span>
      </div>

      {/* Message Feed */}
      <div
        ref={scrollRef}
        style={{
          flex: 1,
          overflowY: "auto",
          padding: "1rem",
          display: "flex",
          flexDirection: "column",
          gap: "1rem",
        }}
      >
        {messages.map((msg) => {
          const isUser = msg.sender === "user";
          const isSystem = msg.sender === "system";

          return (
            <div
              key={msg.id}
              style={{
                display: "flex",
                gap: "0.75rem",
                alignItems: "flex-start",
                alignSelf: isUser ? "flex-end" : "flex-start",
                maxWidth: isSystem ? "100%" : "85%",
              }}
            >
              {!isUser && (
                <div
                  style={{
                    width: "28px",
                    height: "28px",
                    borderRadius: "50%",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    backgroundColor: isSystem ? "rgba(100, 116, 139, 0.2)" : "rgba(0, 240, 255, 0.15)",
                    border: isSystem ? "1px solid #64748b" : "1px solid #00f0ff",
                    flexShrink: 0,
                  }}
                >
                  <Bot size={14} color={isSystem ? "#94a3b8" : "#00f0ff"} />
                </div>
              )}

              <div
                style={{
                  backgroundColor: isUser
                    ? "rgba(0, 210, 180, 0.12)"
                    : isSystem
                    ? "rgba(30, 41, 59, 0.4)"
                    : "rgba(15, 23, 42, 0.75)",
                  border: isUser
                    ? "1px solid rgba(0, 210, 180, 0.3)"
                    : isSystem
                    ? "1px dashed rgba(100, 116, 139, 0.3)"
                    : "1px solid rgba(0, 240, 255, 0.2)",
                  borderRadius: "8px",
                  padding: "0.75rem 1rem",
                  color: isSystem ? "#94a3b8" : "#e2e8f0",
                  fontSize: "0.875rem",
                  lineHeight: "1.5",
                  boxShadow: isUser ? "0 2px 8px rgba(0, 0, 0, 0.2)" : "none",
                }}
              >
                <div className="markdown-content">
                  <ReactMarkdown>{msg.text}</ReactMarkdown>
                  {msg.isStreaming && (
                    <span
                      style={{
                        display: "inline-block",
                        width: "8px",
                        height: "14px",
                        backgroundColor: "#00f0ff",
                        marginLeft: "4px",
                        verticalAlign: "middle",
                        animation: "blink 0.8s infinite",
                      }}
                    />
                  )}
                </div>
                <div style={{ fontSize: "0.65rem", color: "#64748b", marginTop: "0.35rem", textAlign: isUser ? "right" : "left" }}>
                  {new Date(msg.timestamp).toLocaleTimeString()}
                </div>
              </div>

              {isUser && (
                <div
                  style={{
                    width: "28px",
                    height: "28px",
                    borderRadius: "50%",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    backgroundColor: "rgba(0, 210, 180, 0.2)",
                    border: "1px solid #00d2b4",
                    flexShrink: 0,
                  }}
                >
                  <User size={14} color="#00d2b4" />
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Input Bar */}
      <form
        onSubmit={handleSubmit}
        style={{
          display: "flex",
          alignItems: "center",
          gap: "0.5rem",
          padding: "0.75rem 1rem",
          borderTop: "1px solid rgba(0, 240, 255, 0.15)",
          backgroundColor: "rgba(10, 14, 23, 0.8)",
        }}
      >
        <button
          type="button"
          onClick={onMicToggle}
          title={
            isListening
              ? "Microphone Active (PTT)"
              : "Toggle Audio Capture (Phase 4 Speech Stack)"
          }
          style={{
            background: isListening ? "rgba(0, 210, 180, 0.3)" : "rgba(30, 41, 59, 0.6)",
            border: isListening ? "1px solid #00d2b4" : "1px solid rgba(255, 255, 255, 0.1)",
            borderRadius: "6px",
            padding: "0.55rem",
            color: isListening ? "#00d2b4" : "#94a3b8",
            cursor: "pointer",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
          }}
          aria-label="Microphone Control"
        >
          <Mic size={18} />
        </button>

        <input
          type="text"
          value={input}
          disabled={isKillSwitchActive}
          onChange={(e) => setInput(e.target.value)}
          placeholder={
            isKillSwitchActive
              ? "Emergency Halt active. Rearm kill switch to input commands..."
              : "Enter command or message..."
          }
          style={{
            flex: 1,
            backgroundColor: "rgba(15, 23, 42, 0.7)",
            border: "1px solid rgba(0, 240, 255, 0.2)",
            borderRadius: "6px",
            padding: "0.6rem 0.9rem",
            color: "#e2e8f0",
            fontSize: "0.875rem",
            outline: "none",
          }}
        />

        {isStreaming && (
          <button
            type="button"
            onClick={onStopGeneration}
            title="Stop generation"
            aria-label="Stop generation"
            style={{
              background: "rgba(239, 68, 68, 0.2)",
              border: "1px solid #ef4444",
              borderRadius: "6px",
              padding: "0.6rem 0.9rem",
              color: "#f87171",
              fontWeight: 700,
              cursor: "pointer",
              display: "flex",
              alignItems: "center",
              gap: "0.4rem",
              fontSize: "0.85rem",
            }}
          >
            <Square size={13} fill="#ef4444" />
            <span>STOP</span>
          </button>
        )}

        <button
          type="submit"
          disabled={!input.trim() || isKillSwitchActive}
          style={{
            background: !input.trim() || isKillSwitchActive
              ? "rgba(30, 41, 59, 0.5)"
              : "linear-gradient(135deg, #00f0ff, #00a0b0)",
            border: "none",
            borderRadius: "6px",
            padding: "0.6rem 1rem",
            color: !input.trim() || isKillSwitchActive ? "#64748b" : "#050b14",
            fontWeight: 700,
            cursor: !input.trim() || isKillSwitchActive ? "not-allowed" : "pointer",
            display: "flex",
            alignItems: "center",
            gap: "0.4rem",
            fontSize: "0.85rem",
          }}
        >
          <span>SEND</span>
          <Send size={14} />
        </button>
      </form>
    </div>
  );
};
export default ChatPanel;
