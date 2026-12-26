'use strict';

class DeskBotGaze {
  constructor() {
    this.x = { position: 0, velocity: 0, target: 0 };
    this.y = { position: 0, velocity: 0, target: 0 };
    this.lid = 0;
    this.held = false;
  }

  point(x, y) {
    this.held = true;
    this.x.target = Math.max(-1, Math.min(1, x));
    this.y.target = Math.max(-1, Math.min(1, y));
  }

  release() {
    this.held = false;
    this.x.target = this.y.target = 0;
  }

  advance(seconds) {
    const frequency = this.held ? 25 : 16;
    const damping = this.held ? 0.85 : 0.60;
    const decay = frequency * damping;
    const oscillation = frequency * Math.sqrt(1 - damping * damping);
    const sinusoid = Math.sin(oscillation * seconds);
    const cosinusoid = Math.cos(oscillation * seconds);
    const envelope = Math.exp(-decay * seconds);

    for (const axis of [this.x, this.y]) {
      const relative = axis.position - axis.target;
      const slope = (axis.velocity + decay * relative) / oscillation;
      const offset = relative * cosinusoid + slope * sinusoid;
      axis.position = axis.target + envelope * offset;
      axis.velocity = envelope * (oscillation * (-relative * sinusoid + slope * cosinusoid) - decay * offset);
      if (Math.abs(axis.position - axis.target) < 0.001 && Math.abs(axis.velocity) < 0.01) {
        axis.position = axis.target;
        axis.velocity = 0;
      }
    }

    const engagement = this.held ? Math.min(1, Math.hypot(this.x.position, this.y.position)) : 0;
    this.lid += (engagement - this.lid) * (1 - Math.exp(-8 * seconds));
    if (this.lid < 0.002) this.lid = 0;
  }
}

if (typeof module !== 'undefined') module.exports = DeskBotGaze;
