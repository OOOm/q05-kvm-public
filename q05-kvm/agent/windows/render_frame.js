/*
 * 用与浏览器相同的库(qrcode-generator)渲染一帧 1080p 网格，输出 PNG。
 * 用途：证明「JS 渲染的东西，Python 解码器认」——不依赖浏览器就能验证。
 *
 *   node render_frame.js out.png "<payload1>" "<payload2>" ...
 */
const fs = require('fs');
const qrcode = require('qrcode-generator');
const { PNG } = require('pngjs');

const W = 1920, H = 1080, GRID = 2, BORDER = 3;

// 与 Python 的 grid_cells() 完全一致：正方形网格居中
function gridCells(grid) {
  const side = Math.min(H, W);
  const cell = Math.floor(side / grid);
  const oy = Math.floor((H - cell * grid) / 2);
  const ox = Math.floor((W - cell * grid) / 2);
  const out = [];
  for (let r = 0; r < grid; r++)
    for (let c = 0; c < grid; c++) out.push({ y: oy + r * cell, x: ox + c * cell, cell });
  return out;
}

function drawQR(png, payload, x0, y0, cell) {
  const qr = qrcode(0, 'L');
  qr.addData(payload);
  qr.make();
  const n = qr.getModuleCount();
  const total = n + BORDER * 2;
  const scale = Math.max(1, Math.floor((cell * 0.96) / total));
  const px = total * scale;
  const ox = x0 + Math.floor((cell - px) / 2);
  const oy = y0 + Math.floor((cell - px) / 2);

  for (let my = 0; my < total; my++) {
    for (let mx = 0; mx < total; mx++) {
      const inBorder = mx < BORDER || my < BORDER ||
                       mx >= total - BORDER || my >= total - BORDER;
      const dark = !inBorder && qr.isDark(my - BORDER, mx - BORDER);
      const v = dark ? 0 : 255;
      for (let dy = 0; dy < scale; dy++) {
        let idx = (((oy + my * scale + dy) * W) + (ox + mx * scale)) * 4;
        for (let dx = 0; dx < scale; dx++) {
          png.data[idx] = v; png.data[idx + 1] = v; png.data[idx + 2] = v;
          png.data[idx + 3] = 255; idx += 4;
        }
      }
    }
  }
}

const out = process.argv[2];
const payloads = process.argv.slice(3);
const png = new PNG({ width: W, height: H });
png.data.fill(255);
const cells = gridCells(GRID);
payloads.slice(0, cells.length).forEach((p, i) => {
  drawQR(png, p, cells[i].x, cells[i].y, cells[i].cell);
});
fs.writeFileSync(out, PNG.sync.write(png));
console.log(JSON.stringify({ frames: Math.min(payloads.length, cells.length) }));
