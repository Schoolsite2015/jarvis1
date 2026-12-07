import { api, getBaseUrl } from "../api/client";

export interface CallAudioCallbacks {
  onTranscript?: (event: any) => void;
  onError?: (message: string, fallback?: boolean) => void;
  onFallback?: (event: { provider: string; reason: string }) => void;
  onLatency?: (firstAudioMs: number) => void;
  onMeta?: (meta: {
    provider?: string;
    model?: string;
    disclosure?: string;
    cloud_audio_processing?: boolean;
    sample_rate?: number;
  }) => void;
}

export class CallAudioClient {
  private context: AudioContext | null = null;
  private playbackContext: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private socket: WebSocket | null = null;
  private node: AudioWorkletNode | null = null;
  private playbackNode: AudioWorkletNode | null = null;
  private generation = 0;
  private starting = false;
  private cancelOpening: (() => void) | null = null;
  private outputSampleRate = 16000;
  private callbacks: CallAudioCallbacks = {};

  setCallbacks(callbacks: CallAudioCallbacks) {
    this.callbacks = callbacks;
  }

  async start(language: string, consent: boolean, onState: (value: string) => void) {
    if (!consent) throw new Error("Caller consent is required before microphone capture.");
    if (this.starting || this.context) throw new Error("A voice session is already starting or active.");
    const generation = ++this.generation;
    this.starting = true;
    const current = () => {
      if (generation !== this.generation) throw new DOMException("Voice start cancelled.", "AbortError");
    };
    try {
      const context = new AudioContext({ sampleRate: 16000 });
      this.context = context;
      if (context.sampleRate !== 16000) throw new Error("16 kHz browser audio is unavailable.");
      await context.resume();
      current();

      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
        video: false,
      });
      if (generation !== this.generation) {
        stream.getTracks().forEach((track) => track.stop());
        current();
      }
      this.stream = stream;

      await context.audioWorklet.addModule("/receptionist-audio.js");
      current();
      const node = new AudioWorkletNode(context, "receptionist-audio", {
        numberOfInputs: 1,
        numberOfOutputs: 1,
        outputChannelCount: [1],
      });
      this.node = node;

      // Dedicated 24 kHz native playback context for Gemini Live audio; falls back cleanly to capture context.
      let playNode: AudioWorkletNode = node;
      try {
        const playCtx = new AudioContext({ sampleRate: 24000 });
        await playCtx.resume();
        if (generation !== this.generation) {
          await playCtx.close();
          current();
        }
        await playCtx.audioWorklet.addModule("/receptionist-audio.js");
        if (generation !== this.generation) {
          await playCtx.close();
          current();
        }
        const pNode = new AudioWorkletNode(playCtx, "receptionist-playback", {
          numberOfInputs: 0,
          numberOfOutputs: 1,
          outputChannelCount: [1],
        });
        pNode.connect(playCtx.destination);
        this.playbackContext = playCtx;
        this.playbackNode = pNode;
        playNode = pNode;
      } catch {
        // Fallback to capture context if a secondary 24 kHz context isn't supported.
        node.connect(context.destination);
      }

      const session = await api.receptionistLab(language, consent);
      if (generation !== this.generation) {
        await api.receptionistStop();
        current();
      }
      const socket = new WebSocket(
        getBaseUrl().replace(/^http/, "ws") + "/receptionist/audio/" + encodeURIComponent(session.id),
        ["jarvis-call", session.ticket]
      );
      this.socket = socket;
      socket.binaryType = "arraybuffer";

      playNode.port.onmessage = (evt) => {
        if (evt.data?.drained && socket.readyState === WebSocket.OPEN) {
          socket.send(JSON.stringify({ type: "playback_ended" }));
        }
      };

      socket.onmessage = (event) => {
        if (generation !== this.generation) return;
        try {
          if (event.data instanceof ArrayBuffer) {
            if (event.data.byteLength === 0 || event.data.byteLength % 2 !== 0) {
              throw new Error("Invalid voice frame.");
            }
            const targetNode = this.playbackNode || this.node;
            targetNode?.port.postMessage(
              { pcm: event.data, sampleRate: this.outputSampleRate },
              [event.data]
            );
          } else {
            const value = JSON.parse(event.data);
            if (value.type === "connected") {
              this.outputSampleRate = Number(value.sample_rate) || 16000;
              this.callbacks.onMeta?.({
                provider: value.provider,
                model: value.model,
                disclosure: value.disclosure,
                cloud_audio_processing: value.cloud_audio_processing,
                sample_rate: this.outputSampleRate,
              });
            } else if (value.type === "audio_start") {
              this.outputSampleRate = Number(value.sample_rate) || this.outputSampleRate;
            } else if (value.type === "clear_audio") {
              this.playbackNode?.port.postMessage({ clear: true });
              this.node?.port.postMessage({ clear: true });
            } else if (value.type === "state") {
              onState(value.state);
            } else if (value.type === "transcript") {
              this.callbacks.onTranscript?.(value);
            } else if (value.type === "latency" && typeof value.first_audio_ms === "number") {
              this.callbacks.onLatency?.(value.first_audio_ms);
            } else if (value.type === "fallback") {
              this.callbacks.onFallback?.({
                provider: String(value.provider || "local_offline"),
                reason: String(value.reason || ""),
              });
            } else if (value.type === "error") {
              this.callbacks.onError?.(String(value.message || "Voice error"), Boolean(value.fallback));
            }
          }
        } catch {
          this.callbacks.onError?.("Voice stream unavailable.");
          onState("error");
          void this.stop();
        }
      };

      await new Promise<void>((resolve, reject) => {
        const timeout = window.setTimeout(() => reject(new Error("Voice connection timed out.")), 10000);
        const finish = () => {
          window.clearTimeout(timeout);
          this.cancelOpening = null;
        };
        this.cancelOpening = () => {
          finish();
          reject(new DOMException("Voice start cancelled.", "AbortError"));
        };
        socket.onopen = () => {
          finish();
          resolve();
        };
        socket.onerror = () => {
          finish();
          reject(new Error("Voice connection unavailable."));
        };
        socket.onclose = () => {
          finish();
          reject(new Error("Voice session was rejected or closed."));
        };
      });
      current();

      socket.onclose = () => {
        if (this.socket === socket) {
          onState("ended");
          void this.stop();
        }
      };
      socket.onerror = () => {
        this.callbacks.onError?.("Voice connection unavailable.");
        onState("error");
        void this.stop();
      };
      node.port.onmessage = (event) => {
        if (
          generation === this.generation &&
          socket.readyState === WebSocket.OPEN &&
          event.data instanceof ArrayBuffer
        ) {
          socket.send(event.data);
        }
      };
      context.createMediaStreamSource(stream).connect(node);
      if (!this.playbackNode) {
        node.connect(context.destination);
      }
      onState("connected");
    } catch (error) {
      if (generation === this.generation) await this.stop();
      throw error;
    } finally {
      if (generation === this.generation) this.starting = false;
    }
  }

  async stop() {
    this.generation++;
    this.starting = false;
    this.cancelOpening?.();
    this.cancelOpening = null;
    const socket = this.socket;
    this.socket = null;
    try {
      if (socket?.readyState === WebSocket.OPEN) socket.send("end");
      if (socket) {
        socket.onclose = null;
        socket.onerror = null;
        socket.close();
      }
    } finally {
      this.stream?.getTracks().forEach((track) => track.stop());
      this.stream = null;
      this.playbackNode?.port.postMessage({ clear: true });
      this.playbackNode?.disconnect();
      this.playbackNode = null;
      this.node?.port.postMessage({ clear: true });
      this.node?.disconnect();
      this.node = null;
      const playCtx = this.playbackContext;
      this.playbackContext = null;
      if (playCtx && playCtx.state !== "closed") await playCtx.close();
      const context = this.context;
      this.context = null;
      if (context && context.state !== "closed") await context.close();
    }
  }
}
