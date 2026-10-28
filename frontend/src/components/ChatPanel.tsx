import React, { useState, useRef, useEffect } from "react";
import ReactMarkdown from "react-markdown";
import { ArrowUp, Mic, Square, AudioLines } from "lucide-react";
import { ChatMessage, DeviceTaskStatus, OrbState } from "../types/hud";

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

export const ChatPanel: React.FC<ChatPanelProps> = ({ messages, onSendMessage, onMicToggle,
  isListening, isKillSwitchActive, isStreaming = false, onStopGeneration,
  activeModel = "unavailable", orbState = "idle", deviceTask }) => {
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

  return <section className="conversation-panel" data-purpose="command-console-stream" aria-label="JARVIS Conversation Stream">
    <div className="conversation-heading"><div><span className="eyebrow">WORKSPACE / 01</span><h3>Conversation</h3></div>
      <span className="conversation-state" role="status" aria-label={`JARVIS Status: ${orbState}`}><span className={orbState === 'error' ? 'offline-dot' : 'live-dot'} />{isKillSwitchActive ? "PAUSED" : orbState.toUpperCase()}</span>
    </div>
    {deviceTask && <div className="device-task-status" role="status" aria-label="Device task status">
      <strong>{deviceTask.device === "android" ? "PHONE" : deviceTask.device === "pc" ? "PC" : deviceTask.device === "all" ? "ALL DEVICES" : "SELECT DEVICE"}</strong>
      <span>{deviceTask.status.replace(/_/g, " ")}{deviceTask.duplicate ? " · duplicate suppressed" : ""}</span>
      <code title={deviceTask.task_id}>Task {deviceTask.task_id.slice(0, 8)}</code>
      {deviceTask.message && <small>{deviceTask.message}</small>}
    </div>}
    <div ref={scrollRef} tabIndex={0} role="log" aria-label="Messages stream" className="conversation-messages" id="command-stream-container" aria-live="polite">
      {messages.length === 0 ? <div className="conversation-empty"><AudioLines size={23} /><div><h4>What would you like to do?</h4><p>Ask a question, open an approved app, or check your computer.<br />Tap the microphone to speak. Tap again to send.</p></div></div> : messages.map((message) => <article key={message.id} className={`conversation-message message-${message.sender}`}>
        <div className="message-meta"><span>{message.sender === "user" ? "YOU" : message.sender === "system" ? "SYSTEM" : "JARVIS"}</span><time>{new Date(message.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</time></div>
        <div className="markdown-content">{message.sender === "user" ? <p className="whitespace-pre-wrap">{message.text}</p> : <ReactMarkdown components={{a: ({children, ...props}) => <a {...props} target="_blank" rel="noreferrer noopener">{children}</a>}}>{message.text}</ReactMarkdown>}{message.isStreaming && <span className="streaming-caret" />}</div>
      </article>)}
    </div>
    <div className="conversation-composer">
      {isListening && <div className="recording-banner" role="status"><span className="offline-dot" />Microphone on · tap again to transcribe and send<button onClick={onMicToggle}>Finish recording</button></div>}
      <form onSubmit={handleSubmit} id="console-form" className="composer-form">
        <button type="button" onClick={onMicToggle} disabled={isKillSwitchActive} className={`mic-button ${isListening ? "mic-active" : ""}`} title="Tap to record; tap again to send" aria-label="Toggle Microphone" aria-pressed={isListening}><Mic size={19} /></button>
        <input type="text" value={input} onChange={(event) => setInput(event.target.value)} disabled={isKillSwitchActive} placeholder="Message JARVIS or enter directive..." aria-label="Message JARVIS or enter directive" autoComplete="off" />
        {isStreaming ? <button type="button" className="send-button stop-button" onClick={onStopGeneration} aria-label="Stop response"><Square size={17} /></button> : <button type="submit" className="send-button" disabled={isKillSwitchActive || !input.trim()} aria-label="Send message"><ArrowUp size={20} /></button>}
      </form>
      <div className="composer-footer"><span><span className="local-indicator" /> Local processing · {activeModel}</span><span>ENTER TO SEND</span></div>
    </div>
  </section>;
};
