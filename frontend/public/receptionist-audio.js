// Actual duplex 16 kHz mono PCM. This worklet runs only after an opt-in call starts.
class ReceptionistAudio extends AudioWorkletProcessor {
  constructor() {
    super(); this.input = []; this.output = []; this.offset = 0;
    this.port.onmessage = (event) => {
      if (event.data.clear) { this.output = []; this.offset = 0; }
      if (event.data.pcm) {
        // Bound playback backlog; the server paces frames at 20 ms.
        if (this.output.length > 150) { this.output = []; this.offset = 0; }
        this.output.push(new Int16Array(event.data.pcm));
      }
    };
  }
  process(inputs, outputs) {
    const input = inputs[0]?.[0];
    if (input) {
      for (let index = 0; index < input.length; index++) {
        this.input.push(Math.round(Math.max(-1, Math.min(1, input[index])) * 32767));
        if (this.input.length === 320) {
          const pcm = new Int16Array(this.input); this.input = [];
          this.port.postMessage(pcm.buffer, [pcm.buffer]);
        }
      }
    }
    const output = outputs[0]?.[0];
    if (output) for (let index = 0; index < output.length; index++) {
      if (this.output.length) {
        output[index] = this.output[0][this.offset++] / 32768;
        if (this.offset >= this.output[0].length) { this.output.shift(); this.offset = 0; }
      } else output[index] = 0;
    }
    return true;
  }
}
registerProcessor('receptionist-audio', ReceptionistAudio);
