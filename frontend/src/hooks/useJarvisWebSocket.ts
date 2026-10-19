import { useEffect, useRef, useState, useCallback } from "react";
import {
  AuditEntry,
  AutonomyLevel,
  ChatMessage,
  HudNotification,
  OrbState,
  SystemMetrics,
} from "../types/hud";

const DEFAULT_TOKEN = "local-dev-session-token-change-in-production";
const WS_URL = `ws://127.0.0.1:8000/ws?token=${DEFAULT_TOKEN}`;

export function useJarvisWebSocket() {
  const [connectionStatus, setConnectionStatus] = useState<"connected" | "connecting" | "disconnected">("connecting");
  const [orbState, setOrbState] = useState<OrbState>("idle");
  const [autonomyLevel, setAutonomyLevel] = useState<AutonomyLevel>("Balanced");
  const [killSwitchActive, setKillSwitchActive] = useState<boolean>(false);
  const [metrics, setMetrics] = useState<SystemMetrics>({
    cpu_percent: 0,
    ram_used_gb: 0,
    ram_total_gb: 16,
  });
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome-0",
      sender: "system",
      text: "**JARVIS System Initialized.** All Phase 0 foundations verified. Operating in **Phase 1 Application Shell**.",
      timestamp: new Date().toISOString(),
    },
  ]);
  const [auditLogs, setAuditLogs] = useState<AuditEntry[]>([]);
  const [notifications, setNotifications] = useState<HudNotification[]>([]);

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const pingIntervalRef = useRef<NodeJS.Timeout | null>(null);
  const backoffRef = useRef<number>(1000);

  const addNotification = useCallback((level: HudNotification["level"], title: string, message: string) => {
    const newNotif: HudNotification = {
      id: `notif-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`,
      level,
      title,
      message,
      timestamp: new Date().toISOString(),
    };
    setNotifications((prev) => [newNotif, ...prev.slice(0, 9)]);
  }, []);

  const dismissNotification = useCallback((id: string) => {
    setNotifications((prev) => prev.filter((n) => n.id !== id));
  }, []);

  const connect = useCallback(() => {
    if (wsRef.current && (wsRef.current.readyState === WebSocket.OPEN || wsRef.current.readyState === WebSocket.CONNECTING)) {
      return;
    }

    setConnectionStatus("connecting");
    const ws = new WebSocket(WS_URL);
    wsRef.current = ws;

    ws.onopen = () => {
      setConnectionStatus("connected");
      backoffRef.current = 1000;
      addNotification("success", "Core Connected", "WebSocket stream established with 127.0.0.1:8000");

      // Periodic ping
      if (pingIntervalRef.current) clearInterval(pingIntervalRef.current);
      pingIntervalRef.current = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "ping" }));
          ws.send(JSON.stringify({ type: "get_metrics" }));
        }
      }, 10000);
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);

        switch (data.type) {
          case "connection_ack":
            if (data.autonomy_level) setAutonomyLevel(data.autonomy_level);
            if (typeof data.kill_switch_active === "boolean") setKillSwitchActive(data.kill_switch_active);
            if (data.system_metrics) setMetrics(data.system_metrics);
            break;

          case "state_change":
            if (data.state) setOrbState(data.state);
            break;

          case "system_metrics":
            if (data.metrics) setMetrics(data.metrics);
            break;

          case "kill_switch_state":
            setKillSwitchActive(data.active);
            if (data.active) {
              addNotification("error", "Kill Switch ACTIVE", "Emergency stop triggered. Automation paused.");
            } else {
              addNotification("info", "Kill Switch Disarmed", "System resumed normal operation.");
            }
            break;

          case "autonomy_state":
            if (data.level) {
              setAutonomyLevel(data.level);
              addNotification("info", "Autonomy Updated", `Operating mode changed to ${data.level}`);
            }
            break;

          case "chat_message":
            setMessages((prev) => [...prev, {
              id: data.id,
              sender: data.sender,
              text: data.text,
              timestamp: data.timestamp || new Date().toISOString(),
            }]);
            break;

          case "chat_stream":
            setMessages((prev) => {
              const existingIdx = prev.findIndex((m) => m.id === data.id);
              if (existingIdx !== -1) {
                const updated = [...prev];
                updated[existingIdx] = {
                  ...updated[existingIdx],
                  text: updated[existingIdx].text + data.chunk,
                  isStreaming: !data.done,
                };
                return updated;
              } else {
                return [...prev, {
                  id: data.id,
                  sender: "assistant",
                  text: data.chunk,
                  timestamp: new Date().toISOString(),
                  isStreaming: !data.done,
                }];
              }
            });
            break;

          case "audit_entry":
            setAuditLogs((prev) => [data, ...prev.slice(0, 49)]);
            break;

          case "notification":
            addNotification(data.level || "info", data.title || "Alert", data.message || "");
            break;

          case "server_shutdown":
            addNotification("warning", "Core Shutdown", "Backend server initiated graceful shutdown.");
            break;

          default:
            break;
        }
      } catch (err) {
        console.error("Error parsing WebSocket message:", err);
      }
    };

    ws.onclose = () => {
      setConnectionStatus("disconnected");
      if (pingIntervalRef.current) clearInterval(pingIntervalRef.current);

      // Reconnect with exponential backoff
      const delay = Math.min(backoffRef.current, 10000);
      backoffRef.current = delay * 1.5;
      reconnectTimeoutRef.current = setTimeout(() => {
        connect();
      }, delay);
    };

    ws.onerror = (err) => {
      console.warn("WebSocket encounter error:", err);
      ws.close();
    };
  }, [addNotification]);

  useEffect(() => {
    connect();
    return () => {
      if (reconnectTimeoutRef.current) clearTimeout(reconnectTimeoutRef.current);
      if (pingIntervalRef.current) clearInterval(pingIntervalRef.current);
      if (wsRef.current) wsRef.current.close();
    };
  }, [connect]);

  const sendUserMessage = useCallback((text: string) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "user_message", text }));
    } else {
      addNotification("error", "Offline", "Cannot send message: WebSocket is disconnected.");
    }
  }, [addNotification]);

  const toggleKillSwitch = useCallback((forceActive?: boolean) => {
    const nextState = forceActive !== undefined ? forceActive : !killSwitchActive;
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "kill_switch", active: nextState }));
    } else {
      // Local fallback
      setKillSwitchActive(nextState);
    }
  }, [killSwitchActive]);

  const updateAutonomy = useCallback((level: AutonomyLevel) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "set_autonomy", level }));
    }
  }, []);

  const triggerTestState = useCallback((state: OrbState) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "set_state", state }));
    } else {
      setOrbState(state);
    }
  }, []);

  return {
    connectionStatus,
    orbState,
    autonomyLevel,
    killSwitchActive,
    metrics,
    messages,
    auditLogs,
    notifications,
    sendUserMessage,
    toggleKillSwitch,
    updateAutonomy,
    triggerTestState,
    dismissNotification,
    addNotification,
  };
}
