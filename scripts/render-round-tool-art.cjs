'use strict';

// Run after editing the shapes in the 圆屏 2.1 design. The firmware build
// consumes the checked-in RGB565A8 pack and does not launch a browser.
const fs = require('node:fs');
const path = require('node:path');
const { deflateSync } = require('node:zlib');
const vm = require('node:vm');
const { chromium } = require(process.env.DESKBOT_PLAYWRIGHT_MODULE || 'playwright');

const root = path.resolve(__dirname, '..');
const design = fs.readFileSync(path.join(root, 'docs/round-ui/design-v2.1.html'), 'utf8');
const board = path.join(root, 'firmware/body/main/boards/esp_vocat');
const { tool_ui: theme } = JSON.parse(fs.readFileSync(path.join(board, 'display-menu-layout.json'), 'utf8'));
const artwork = vm.runInNewContext(design.slice(design.indexOf('const glyphs = {'), design.indexOf('function pill(')) +
  '\n({fish: woodfishFigure(), shell: shellFigure(), fishIcon: icon("woodfish"), shellIcon: icon("shell")})');

function colorize(svg, accent, { edge, glow }) {
  const colors = { accent, edge, glow, 'screen-bg': theme.surface.color_token ? '#08090b' : theme.surface };
  return svg.replace(/var\(--([\w-]+)\)/g, (_, name) => colors[name])
    .replace('<svg ', '<svg xmlns="http://www.w3.org/2000/svg" ')
    .replace('class="woodfish-grain"', 'opacity=".25"')
    .replace('currentColor', accent);
}

async function main() {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.DESKBOT_BROWSER_EXECUTABLE });
  try {
    const page = await browser.newPage();
    const fish = colorize(artwork.fish, theme.fish, theme.woodfish);
    const mallet = fish.match(/<g class="woodfish-mallet">[\s\S]*?<\/g>/)[0];
    const layers = {
      Woodfish: [fish.replace(mallet, ''), 162, 138],
      Mallet: [fish.slice(0, fish.indexOf('</defs>') + 7) + mallet + '</svg>', 64, 62,
        theme.woodfish.mallet_x, theme.woodfish.mallet_y],
      ShellFigure: [colorize(artwork.shell, theme.shell, theme.shell_face), 128, 102],
      WoodfishIcon: [colorize(artwork.fishIcon, theme.fish, theme.woodfish), 20, 20],
      ShellIcon: [colorize(artwork.shellIcon, theme.shell, theme.shell_face), 20, 20],
    };
    const pack = {};
    for (const [name, [svg, width, height, x = 0, y = 0]] of Object.entries(layers)) {
      const pixels = await page.evaluate(async ({ svg, width, height, x, y }) => {
        const image = new Image();
        image.src = 'data:image/svg+xml,' + encodeURIComponent(svg);
        await image.decode();
        const canvas = document.createElement('canvas');
        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext('2d');
        ctx.drawImage(image, -x, -y, x || y ? 162 : width, x || y ? 138 : height);
        const rgba = ctx.getImageData(0, 0, width, height).data;
        const count = width * height;
        const packed = new Uint8Array(count * 3);
        for (let index = 0; index < count; index++) {
          const [r, g, b, a] = rgba.subarray(index * 4, index * 4 + 4);
          const color = (Math.round(r * 31 / 255) << 11) | (Math.round(g * 63 / 255) << 5) | Math.round(b * 31 / 255);
          packed[index * 2] = color;
          packed[index * 2 + 1] = color >> 8;
          packed[count * 2 + index] = a;
        }
        return Array.from(packed);
      }, { svg, width, height, x, y });
      pack[name] = { width, height, data: deflateSync(Buffer.from(pixels)).toString('base64') };
    }
    fs.writeFileSync(path.join(board, 'round-tool-art.json'), JSON.stringify(pack, null, 2) + '\n');
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
