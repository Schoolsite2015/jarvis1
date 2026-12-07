// Duplex 16 kHz mono PCM capture + 16/24 kHz PCM playback with instant barge-in clear.
class ReceptionistAudio extends AudioWorkletProcessor {
  constructor() {
    super();
    this.input = [];
    this.queue = [];
    this.queueSamples = 0;
    this.chunkIdx = 0;
    this.pos = 0.0;
    this.srcRate = sampleRate;
    this.playing = false;

    this.port.onmessage = (event) => {
      if (event.data.clear) {
        this.queue = [];
        this.queueSamples = 0;
        this.chunkIdx = 0;
        this.pos = 0.0;
        this.playing = false;
        return;
      }
      if (event.data.pcm) {
        const pcm = new Int16Array(event.data.pcm);
        if (!pcm.length) return;
        const incomingRate = Number(event.data.sampleRate) || sampleRate;
        this.srcRate = incomingRate;
        // Bound backlog at ~60 seconds so bursty cloud frames do not drop speech.
        const maxSamples = Math.max(incomingRate * 60, 16000 * 60);
        if (this.queueSamples + pcm.length > maxSamples) {
          this.queue = [];
          this.queueSamples = 0;
          this.chunkIdx = 0;
          this.pos = 0.0;
        }
        this.queue.push(pcm);
        this.queueSamples += pcm.length;
        this.playing = true;
      }
    };
  }

  _sampleAt(index) {
    let idx = this.chunkIdx;
    let remaining = index;
    while (idx < this.queue.length) {
      const chunk = this.queue[idx];
      if (remaining < chunk.length) {
        return chunk[remaining] / 32768;
      }
      remaining -= chunk.length;
      idx++;
    }
    return 0;
  }

  _consume(count) {
    while (count > 0 && this.chunkIdx < this.queue.length) {
      const head = this.queue[this.chunkIdx];
      if (count >= head.length) {
        count -= head.length;
        this.queueSamples -= head.length;
        this.chunkIdx++;
      } else {
        this.queue[this.chunkIdx] = head.subarray(count);
        this.queueSamples -= count;
        count = 0;
      }
    }
    if (this.chunkIdx > 0) {
      this.queue.splice(0, this.chunkIdx);
      this.chunkIdx = 0;
    }
  }

  process(inputs, outputs) {
    const input = inputs[0]?.[0];
    if (input) {
      for (let index = 0; index < input.length; index++) {
        this.input.push(Math.round(Math.max(-1, Math.min(1, input[index])) * 32767));
        if (this.input.length === 320) {
          const pcm = new Int16Array(this.input);
          this.input = [];
          this.port.postMessage(pcm.buffer, [pcm.buffer]);
        }
      }
    }

    const output = outputs[0]?.[0];
    if (output) {
      const ratio = this.srcRate / sampleRate;
      if (Math.abs(ratio - 1.0) < 0.001) {
        for (let i = 0; i < output.length; i++) {
          if (this.queueSamples > 0) {
            output[i] = this._sampleAt(0);
            this._consume(1);
          } else {
            output[i] = 0;
          }
        }
      } else {
        for (let i = 0; i < output.length; i++) {
          if (this.queueSamples > 1) {
            const base = Math.floor(this.pos);
            const frac = this.pos - base;
            const s0 = this._sampleAt(base);
            const s1 = this._sampleAt(base + 1);
            output[i] = s0 + (s1 - s0) * frac;
            this.pos += ratio;
            const drop = Math.floor(this.pos);
            if (drop > 0) {
              this._consume(drop);
              this.pos -= drop;
            }
          } else if (this.queueSamples === 1) {
            output[i] = this._sampleAt(0);
            this._consume(1);
            this.pos = 0.0;
          } else {
            output[i] = 0;
            this.pos = 0.0;
          }
        }
      }
      if (this.playing && this.queueSamples === 0) {
        this.playing = false;
        this.port.postMessage({ drained: true });
      }
    }
    return true;
  }
}

registerProcessor('receptionist-audio', ReceptionistAudio);
registerProcessor('receptionist-playback', ReceptionistAudio);
