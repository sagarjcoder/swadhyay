class Recorder extends AudioWorkletProcessor {
  constructor() {
    super();
    this.pcm = new Int16Array(1600);
    this.size = 0;
  }
  process(inputs) {
    const channel = inputs[0]?.[0];
    if (channel)
      for (const sample of channel) {
        this.pcm[this.size++] = Math.max(-1, Math.min(1, sample)) * 32767;
        if (this.size === this.pcm.length) {
          this.port.postMessage(this.pcm.buffer);
          this.size = 0;
        }
      }
    return true;
  }
}
registerProcessor("recorder", Recorder);
