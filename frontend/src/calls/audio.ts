import { api, getBaseUrl } from "../api/client";

export class CallAudioClient {
  private context: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private socket: WebSocket | null = null;
  private node: AudioWorkletNode | null = null;
  private generation = 0;
  private starting = false;
  private cancelOpening: (() => void) | null = null;

  async start(language: string, consent: boolean, onState: (value: string) => void) {
    if (!consent) throw new Error("Caller consent is required before microphone capture.");
    if (this.starting || this.context) throw new Error("A voice session is already starting or active.");
    const generation = ++this.generation;
    this.starting = true;
    const current = () => { if (generation !== this.generation) throw new DOMException("Voice start cancelled.", "AbortError"); };
    try {
      const context = new AudioContext({ sampleRate: 16000 }); this.context = context;
      if (context.sampleRate !== 16000) throw new Error("16 kHz browser audio is unavailable.");
      await context.resume(); current();
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true }, video: false });
      if (generation !== this.generation) { stream.getTracks().forEach((track) => track.stop()); current(); }
      this.stream = stream;
      await context.audioWorklet.addModule("/receptionist-audio.js"); current();
      const node = new AudioWorkletNode(context, "receptionist-audio", { numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [1] }); this.node = node;
      const session = await api.receptionistLab(language, consent);
      if (generation !== this.generation) { await api.receptionistStop(); current(); }
      const socket = new WebSocket(getBaseUrl().replace(/^http/, "ws") + "/receptionist/audio/" + encodeURIComponent(session.id), ["jarvis-call", session.ticket]);
      this.socket = socket; socket.binaryType = "arraybuffer";
      socket.onmessage = (event) => {
        if (generation !== this.generation) return;
        try {
          if (event.data instanceof ArrayBuffer) {
            if (event.data.byteLength !== 640) throw new Error("Invalid voice frame.");
            node.port.postMessage({ pcm: event.data }, [event.data]);
          } else {
            const value = JSON.parse(event.data);
            if (value.type === "clear_audio") node.port.postMessage({ clear: true });
            if (value.type === "state") onState(value.state);
            if (value.type === "error") onState(value.message);
          }
        } catch { onState("Voice stream unavailable."); void this.stop(); }
      };
      await new Promise<void>((resolve, reject) => {
        const timeout = window.setTimeout(() => reject(new Error("Voice connection timed out.")), 10000);
        const finish = () => { window.clearTimeout(timeout); this.cancelOpening = null; };
        this.cancelOpening = () => { finish(); reject(new DOMException("Voice start cancelled.", "AbortError")); };
        socket.onopen = () => { finish(); resolve(); };
        socket.onerror = () => { finish(); reject(new Error("Voice connection unavailable.")); };
        socket.onclose = () => { finish(); reject(new Error("Voice session was rejected or closed.")); };
      });
      current();
      socket.onclose = () => { if (this.socket === socket) { onState("ended"); void this.stop(); } };
      socket.onerror = () => { onState("Voice connection unavailable."); void this.stop(); };
      node.port.onmessage = (event) => { if (generation === this.generation && socket.readyState === WebSocket.OPEN) socket.send(event.data); };
      context.createMediaStreamSource(stream).connect(node); node.connect(context.destination); onState("connected");
    } catch (error) {
      if (generation === this.generation) await this.stop();
      throw error;
    } finally { if (generation === this.generation) this.starting = false; }
  }

  async stop() {
    this.generation++; this.starting = false;
    this.cancelOpening?.(); this.cancelOpening = null;
    const socket = this.socket; this.socket = null;
    try {
      if (socket?.readyState === WebSocket.OPEN) socket.send("end");
      if (socket) { socket.onclose = null; socket.onerror = null; socket.close(); }
    } finally {
      this.stream?.getTracks().forEach((track) => track.stop()); this.stream = null;
      this.node?.port.postMessage({ clear: true }); this.node?.disconnect(); this.node = null;
      const context = this.context; this.context = null;
      if (context && context.state !== "closed") await context.close();
    }
  }
}
