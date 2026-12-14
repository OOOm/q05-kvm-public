/*
 * Q5 光学通道协议 —— 与 Python 侧 q05kvm/qrxfer.py 必须逐字节一致。
 *
 * 清单帧: Q5M{块数:05d}{块大小:05d}{总字节:08d}{sha256:64}
 * 数据帧: Q5D{序号:05d}{crc32:08x}{base64}
 *
 * 同一份实现同时给浏览器（渲染端）和 Node（契约测试）用，
 * 所以这里不依赖任何环境特有的 API（base64 手写、crc32 手算）。
 */
(function (root, factory) {
  const lib = factory();
  if (typeof module === 'object' && module.exports) module.exports = lib;
  else root.Q5 = lib;
})(typeof self !== 'undefined' ? self : this, function () {
  const CHUNK = 400;
  const GRID = 2;

  const CRC_TABLE = (function () {
    const t = new Uint32Array(256);
    for (let n = 0; n < 256; n++) {
      let c = n;
      for (let k = 0; k < 8; k++) c = (c & 1) ? (0xEDB88320 ^ (c >>> 1)) : (c >>> 1);
      t[n] = c >>> 0;
    }
    return t;
  })();

  function crc32(u8) {
    let c = 0xFFFFFFFF;
    for (let i = 0; i < u8.length; i++) c = CRC_TABLE[(c ^ u8[i]) & 0xFF] ^ (c >>> 8);
    return ((c ^ 0xFFFFFFFF) >>> 0);
  }

  function crcHex(u8) {
    return crc32(u8).toString(16).padStart(8, '0');
  }

  const B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';

  function b64(u8) {
    let out = '';
    let i = 0;
    for (; i + 2 < u8.length; i += 3) {
      const n = (u8[i] << 16) | (u8[i + 1] << 8) | u8[i + 2];
      out += B64[(n >>> 18) & 63] + B64[(n >>> 12) & 63] + B64[(n >>> 6) & 63] + B64[n & 63];
    }
    const rest = u8.length - i;
    if (rest === 1) {
      const n = u8[i] << 16;
      out += B64[(n >>> 18) & 63] + B64[(n >>> 12) & 63] + '==';
    } else if (rest === 2) {
      const n = (u8[i] << 16) | (u8[i + 1] << 8);
      out += B64[(n >>> 18) & 63] + B64[(n >>> 12) & 63] + B64[(n >>> 6) & 63] + '=';
    }
    return out;
  }

  async function sha256hex(u8) {
    const digest = await crypto.subtle.digest('SHA-256', u8);
    return Array.from(new Uint8Array(digest))
      .map((b) => b.toString(16).padStart(2, '0'))
      .join('');
  }

  function pad(v, width) {
    return String(v).padStart(width, '0');
  }

  function buildManifest(count, chunkSize, size, digest) {
    return 'Q5M' + pad(count, 5) + pad(chunkSize, 5) + pad(size, 8) + digest;
  }

  function buildData(idx, chunk) {
    return 'Q5D' + pad(idx, 5) + crcHex(chunk) + b64(chunk);
  }

  async function buildAll(u8) {
    const count = Math.max(1, Math.ceil(u8.length / CHUNK));
    const manifest = buildManifest(count, CHUNK, u8.length, await sha256hex(u8));
    const data = [];
    for (let i = 0; i < count; i++) {
      data.push(buildData(i, u8.subarray(i * CHUNK, (i + 1) * CHUNK)));
    }
    return { count, manifest, data };
  }

  return { CHUNK, GRID, crc32, crcHex, b64, sha256hex, buildManifest, buildData, buildAll };
});
