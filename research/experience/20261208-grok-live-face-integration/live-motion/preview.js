'use strict';

const side = 360;
const intervalMs = 40;

class LiveFace extends DeskBotLayeredFace {
  constructor(bytes) {
    super(bytes);
    this.displayedPose = this.pose;
    this.weight = 1;
  }

  setListening(listening) {
    this.freezePose = this.displayedPose;
    this.request(listening ? 'listening' : 'idle');
    this.freezePose = null;
    this.weight = 0;
  }

  freeze() {
    const authoredPose = this.pose;
    try {
      if (this.freezePose) this.pose = this.freezePose;
      super.freeze();
    } finally {
      this.pose = authoredPose;
    }
  }

  renderMotion(gaze, enabled, elapsed) {
    const transitioning = this.phase === 'entry' || this.phase === 'exit';
    this.weight = transitioning ? 0 : Math.min(1, this.weight + elapsed / 180);
    const weight = enabled ? this.weight : 0;
    const shiftX = gaze.x.position * 19 * weight;
    const shiftY = gaze.y.position * 12 * weight;
    const height = 1 - gaze.lid * 0.10 * weight;
    const authoredPose = this.pose;
    if (shiftX || shiftY || height !== 1) {
      this.pose = {
        ...authoredPose,
        eyes: authoredPose.eyes.map((layer, index) => {
          if (!layer.r) return layer;
          const white = authoredPose.eyes[index - index % 2].r;
          if (!white) return layer;
          const [left, top, right, bottom] = layer.r;
          const centerY = (white[1] + white[3]) / 2;
          const dx = index % 2 ? shiftX : 0;
          const dy = index % 2 ? shiftY : 0;
          return {
            ...layer,
            r: [left + dx, centerY + (top - centerY) * height + dy,
              right + dx, centerY + (bottom - centerY) * height + dy],
          };
        }),
      };
    }
    try {
      const frame = this.frame();
      this.displayedPose = this.pose;
      return frame;
    } finally {
      this.pose = authoredPose;
    }
  }
}

const asset = '__DFM_BASE64__';
const face = new LiveFace(Uint8Array.from(atob(asset), character => character.charCodeAt(0)));
const canvas = document.querySelector('#face');
const context = canvas.getContext('2d');
const toggle = document.querySelector('#live');
const stateButton = document.querySelector('#listening');
const indicator = document.querySelector('#status');
const gaze = new DeskBotGaze();
let pointer = null;
let listening = false;
let lastFrame = null;
let nextFrame = null;
let lastStatus = '';

function updatePoint(event) {
  const bounds = canvas.getBoundingClientRect();
  gaze.point(2 * (event.clientX - bounds.left) / bounds.width - 1,
    2 * (event.clientY - bounds.top) / bounds.height - 1);
}

function release() {
  pointer = null;
  gaze.release();
}

canvas.addEventListener('pointerdown', event => {
  if (!event.isPrimary || event.button !== 0 || pointer !== null || !toggle.checked) return;
  pointer = event.pointerId;
  canvas.setPointerCapture(pointer);
  updatePoint(event);
});
canvas.addEventListener('pointermove', event => {
  if (event.pointerId === pointer) updatePoint(event);
});
for (const eventName of ['pointerup', 'pointercancel', 'lostpointercapture']) {
  canvas.addEventListener(eventName, event => {
    if (event.pointerId === pointer) release();
  });
}
window.addEventListener('blur', release);
document.addEventListener('visibilitychange', () => {
  if (document.hidden) {
    release();
    lastFrame = null;
    nextFrame = null;
  }
});

toggle.addEventListener('change', () => {
  if (!toggle.checked) release();
});

stateButton.addEventListener('click', () => {
  listening = !listening;
  face.setListening(listening);
  stateButton.setAttribute('aria-pressed', String(listening));
});

function paint(now) {
  const elapsed = lastFrame === null ? 0 : now - lastFrame;
  if (nextFrame === null || now >= nextFrame) {
    nextFrame = nextFrame === null || elapsed > 100 ? now + intervalMs
      : nextFrame + intervalMs * (1 + Math.floor((now - nextFrame) / intervalMs));
    lastFrame = now;
    const elapsedMs = Math.min(elapsed, 100);
    gaze.advance(elapsedMs / 1000);
    face.advance(elapsedMs);
    context.drawImage(face.renderMotion(gaze, toggle.checked, elapsedMs), 0, 0);
    const status = face.phase === 'entry' || face.phase === 'exit' ? '切换中'
      : !toggle.checked ? '实时视线关闭'
      : gaze.held ? '跟随触点'
      : gaze.x.velocity || gaze.y.velocity ? '松手回中'
      : listening ? '聆听预览' : '待机';
    if (status !== lastStatus) {
      indicator.textContent = status;
      lastStatus = status;
    }
  }
  requestAnimationFrame(paint);
}
requestAnimationFrame(paint);
