'use strict';

function createHomePreview(ctx, layout, objects, icons, listen, engine) {
  const { width, height } = layout.screen;
  const bindings = layout.home_overlays;
  const status = bindings.status_bar;
  const colors = value => '#' + value.toString(16).padStart(6, '0');

  function position(object, w, h) {
    const x = Math.trunc((width - w) / 2) + object.x;
    const y = object.align === 'GFX_ALIGN_TOP_MID' ? object.y : Math.trunc((height - h) / 2) + object.y;
    return { x, y, w, h };
  }

  function drawIcon(objectName, asset) {
    const image = icons[asset];
    const box = position(objects[objectName], image.width, image.height);
    ctx.drawImage(image, box.x, box.y);
  }

  function drawLabel(name, value, elapsed) {
    const object = objects[name];
    const battery = name === status.battery_object;
    const box = position(object, object.width, object.height);
    ctx.save();
    ctx.beginPath();
    ctx.rect(box.x, box.y, box.w, box.h);
    ctx.clip();
    // GFX starts at the label's top. Maison 12 has a 15 px line and a 4 px descender.
    ctx.font = battery ? '12px Arial, sans-serif' : '20px "Microsoft YaHei", sans-serif';
    ctx.fillStyle = colors(object.label.color);
    ctx.textBaseline = battery ? 'alphabetic' : 'middle';
    const textWidth = ctx.measureText(value).width;
    const scroll = object.label.long_mode;
    if (battery || textWidth <= box.w || scroll.type !== 'GFX_LABEL_LONG_SCROLL') {
      ctx.textAlign = 'center';
      ctx.fillText(value, box.x + box.w / 2, box.y + (battery ? 11 : box.h / 2), box.w);
    } else {
      const distance = textWidth + box.w;
      const shifted = Math.floor(Math.max(0, elapsed - 800) / scroll.speed) % distance;
      ctx.textAlign = 'left';
      ctx.fillText(value, box.x - shifted, box.y + box.h / 2);
    }
    ctx.restore();
  }

  function drawListening(elapsed) {
    const { atlas, frame_width: w, frame_height: h, columns } = listen;
    const frame = Math.floor(elapsed * bindings.listening.fps / 1000) % listen.frame_count;
    const box = position(objects[bindings.listening.object], w, h);
    ctx.drawImage(atlas, frame % columns * w, Math.floor(frame / columns) * h, w, h, box.x, box.y, w, h);
  }

  return function drawHome(mode, elapsed, charging, level) {
    if (mode === 'standby') {
      // The controls simulate the gauge. The firmware decides what is valid and charging.
      const state = engine.battery(Number.isInteger(level) ? level : -1, charging ? 180 : -90,
                                   level === 100 ? 0x208 : charging ? 0x08 : 0x09, 0);
      if (state >= 0) drawIcon(status.status_object, status.battery_asset);
      if (state === 1) drawIcon(status.charge_object, status.charge_asset);
      drawLabel(status.battery_object, state >= 0 ? String(level) : '--', elapsed);
      const date = new Date();
      const clock = [date.getHours(), date.getMinutes()].map(value => String(value).padStart(2, '0')).join(':');
      drawLabel(status.clock_object, clock, elapsed);
    } else if (mode === 'listening') {
      drawListening(elapsed);
      drawIcon(status.status_object, bindings.listening.status_asset);
    } else {
      const overlay = bindings[mode];
      const caption = {
        caption: '你好呀，今天过得怎么样？',
        notification: '网络已连接',
        wifi_setup: '手机连接热点 Xiaozhi-XXXX，浏览器访问 192.168.4.1',
      }[mode];
      drawIcon(status.status_object, overlay.status_asset ?? bindings.caption.status_asset);
      drawLabel(overlay.object, caption, elapsed);
    }
  };
}
