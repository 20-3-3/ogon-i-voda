// Deterministic, same-origin transport for CI browsers with UDP disabled.
// Exercises QR encoding, room protocol and packet loss, not ICE connectivity.
class TestChannel {
  constructor(label) {
    this.label = label;
    this.readyState = 'connecting';
  }
  open(id) {
    this.bus = new BroadcastChannel(id + this.label);
    this.bus.onmessage = e => this.onmessage?.(e);
    this.readyState = 'open';
    this.onopen?.();
  }
  send(data) { if (!window.drop) this.bus.postMessage(data); }
  close() { this.bus?.close(); this.readyState = 'closed'; this.onclose?.(); }
}
window.RTCPeerConnection = class {
  constructor() {
    this.channels = [];
    this.iceGatheringState = 'complete';
    this.id = crypto.randomUUID();
  }
  createDataChannel(label) {
    const ch = new TestChannel(label);
    this.channels.push(ch);
    return ch;
  }
  createOffer() { return { type: 'offer', sdp: 'a=candidate:' + this.id + '\r\n' }; }
  createAnswer() { return { type: 'answer', sdp: this.remoteDescription.sdp }; }
  setLocalDescription(desc) { this.localDescription = desc; }
  setRemoteDescription(desc) {
    this.remoteDescription = desc;
    if (desc.type === 'offer') {
      for (const label of ['duo', 'duo-safe']) this.ondatachannel({channel: this.createDataChannel(label)});
    }
    for (const ch of this.channels) ch.open(desc.sdp);
  }
  close() { this.channels.forEach(ch => ch.close()); }
};
