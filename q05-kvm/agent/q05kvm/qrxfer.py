"""
光学通道：把文件切成二维码，一帧显示多个，摄像头逐帧收回。

为什么比 OCR 强
---------------
二维码自带 Reed-Solomon 纠错 + 每帧自带校验，是**自校验、自同步**的。
OCR 读错一个字就全错；二维码读不出来直接就是"这一帧没收到"，可以重来。

实测（1080p、模拟 MJPEG q75、2x2 网格、每码 450 B）：

    每帧 1800 B，解码耗时 ~95 ms
    850 KB 文件 → 约 47 秒（理论）/ 1.5~3 分钟（含丢帧重传）

对比键盘通道的 5.8 小时，快了两个数量级。

协议
----
清单帧（单独显示，小码）：
    Q5M{n:05d}{chunk_size:05d}{size:08d}{sha256hex:64}

数据帧（2x2 网格里各一块）：
    Q5D{idx:05d}{crc32:08x}{base64块数据}

接收端只要**不停扫**：清单可能收到多次，数据帧丢了自己会再来一遍
（发送端是循环播放的），所以**不需要回传通道**。
"""

from __future__ import annotations

import base64
import hashlib
import re
import time
import zlib
from dataclasses import dataclass, field
from typing import Any, Iterable

import cv2
import numpy as np

CHUNK = 400          # 每个二维码承载的原始字节数（扫参数实测：400B + EC=L 最稳）
GRID = 2             # 一帧 2x2
MANIFEST_RE = re.compile(r"^Q5M(\d{5})(\d{5})(\d{8})([0-9a-f]{64})$")
DATA_RE = re.compile(r"^Q5D(\d{5})([0-9a-f]{8})([A-Za-z0-9+/=]*)$")


# ------------------------------------------------------------------ 编码
def build_manifest(n_chunks: int, chunk_size: int, size: int, digest: str) -> str:
    return f"Q5M{n_chunks:05d}{chunk_size:05d}{size:08d}{digest}"


def build_data(idx: int, chunk: bytes) -> str:
    return f"Q5D{idx:05d}{zlib.crc32(chunk) & 0xFFFFFFFF:08x}{base64.b64encode(chunk).decode()}"


def parse_payload(payload: str) -> dict | None:
    m = MANIFEST_RE.match(payload)
    if m:
        return {
            "kind": "manifest",
            "chunks": int(m.group(1)),
            "chunk_size": int(m.group(2)),
            "size": int(m.group(3)),
            "sha256": m.group(4),
        }
    m = DATA_RE.match(payload)
    if m:
        try:
            raw = base64.b64decode(m.group(3), validate=True)
        except Exception:
            return None
        if zlib.crc32(raw) & 0xFFFFFFFF != int(m.group(2), 16):
            return None          # 校验不过，这个块就当没收到
        return {"kind": "data", "idx": int(m.group(1)), "data": raw}
    return None


def plan_frames(data: bytes, chunk: int = CHUNK) -> tuple[str, list[str]]:
    """把文件拆成「清单 + 数据块」。Windows 端照着这个循环播放即可。"""
    chunks = [data[i: i + chunk] for i in range(0, len(data), chunk)] or [b""]
    manifest = build_manifest(len(chunks), chunk, len(data),
                              hashlib.sha256(data).hexdigest())
    return manifest, [build_data(i, c) for i, c in enumerate(chunks)]


# ------------------------------------------------------------------ 网格几何
def grid_cells(shape: tuple[int, int], grid: int) -> list[tuple[int, int, int, int, int]]:
    """返回 (row, col, y0, x0, cell)。

    必须是正方形网格并居中——渲染端和解码端共用这一个函数，
    否则两边算出来的格子对不上（第二列会整体错位，表现为"老是漏一半"）。
    """
    h, w = shape[:2]
    side = min(h, w)
    cell = side // grid
    oy, ox = (h - cell * grid) // 2, (w - cell * grid) // 2
    return [(r, c, oy + r * cell, ox + c * cell, cell)
            for r in range(grid) for c in range(grid)]


# ------------------------------------------------------------------ 参考渲染器
def render_frame(payloads: list[str], size: tuple[int, int] = (1920, 1080),
                 grid: int = GRID, border: int = 3) -> np.ndarray:
    """参考实现：把若干 payload 画成网格。测试和给 Windows 端对照用。"""
    import qrcode
    from qrcode.constants import ERROR_CORRECT_L

    w, h = size
    canvas = np.full((h, w), 255, np.uint8)
    cells = grid_cells((h, w), grid)
    for (_, _, y0, x0, cell), payload in zip(cells, payloads[: grid * grid]):
        q = qrcode.QRCode(error_correction=ERROR_CORRECT_L, box_size=1, border=border)
        q.add_data(payload)
        q.make(fit=True)
        img = q.make_image(fill_color="black", back_color="white").convert("L")
        side = max(img.size)
        scale = max(1, int(cell * 0.96) // side)
        img = img.resize((img.size[0] * scale, img.size[1] * scale), 0)
        arr = np.array(img)
        y = y0 + (cell - arr.shape[0]) // 2
        x = x0 + (cell - arr.shape[1]) // 2
        canvas[y: y + arr.shape[0], x: x + arr.shape[1]] = arr
    return canvas


def simulate_capture(frame: np.ndarray, quality: int = 75, blur: float = 0.6) -> np.ndarray:
    """模拟 UVC + MJPEG 采集后的画质退化。测试用。"""
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
    gray = cv2.imdecode(buf, cv2.IMREAD_GRAYSCALE)
    return cv2.GaussianBlur(gray, (3, 3), blur) if blur else gray


# ------------------------------------------------------------------ 解码
_DET = None


def _detector():
    global _DET
    if _DET is None:
        _DET = cv2.QRCodeDetector()
    return _DET


def _decode_one(gray: np.ndarray) -> str | None:
    try:
        text, _, _ = _detector().detectAndDecode(gray)
        return text or None
    except cv2.error:
        return None


def decode_frame(frame: np.ndarray, grid: int = GRID) -> list[dict]:
    """一帧里所有能解出来的条目。

    为什么不是只用 detectAndDecodeMulti：它经常"漏一个就当整帧失败"，
    实测 2x2 会稳定漏掉 1/4。所以我们按已知布局**逐格单独解**，
    多码检测只当快速路径用。布局是协议的一部分，本来就已知。
    """
    gray = frame if frame.ndim == 2 else cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    found: dict[str, dict] = {}

    def take(text: str | None) -> None:
        if not text:
            return
        t = text.strip()
        entry = parse_payload(t)
        if entry:
            found[t] = entry

    # 快速路径：整帧多码
    try:
        ok, texts, _, _ = _detector().detectAndDecodeMulti(gray)
        if ok and texts:
            for t in texts:
                take(t)
    except cv2.error:
        pass

    # 稳妥路径：按同一套网格几何逐格解
    for _, _, y0, x0, cell in grid_cells(gray.shape, grid):
        take(_decode_one(gray[y0: y0 + cell, x0: x0 + cell]))

    return list(found.values())


# ------------------------------------------------------------------ 重组
@dataclass
class Reassembler:
    manifest: dict | None = None
    chunks: dict[int, bytes] = field(default_factory=dict)

    @property
    def total(self) -> int | None:
        return self.manifest["chunks"] if self.manifest else None

    @property
    def have(self) -> int:
        return len(self.chunks)

    @property
    def complete(self) -> bool:
        t = self.total
        return t is not None and all(i in self.chunks for i in range(t))

    def add(self, entry: dict) -> bool:
        """喂一个解码结果。返回 True 表示状态有更新。"""
        if entry["kind"] == "manifest":
            if self.manifest is None:
                self.manifest = entry
                return True
            return False
        idx = entry["idx"]
        if idx in self.chunks:
            return False
        self.chunks[idx] = entry["data"]
        return True

    def fill_from(self, entries: Iterable[dict]) -> int:
        return sum(1 for e in entries if self.add(e))

    def missing(self) -> list[int]:
        t = self.total
        if t is None:
            return []
        return [i for i in range(t) if i not in self.chunks]

    def assemble(self) -> bytes:
        """拼回去并校验整体 sha256。任何一块缺失或整体校验失败都抛异常。"""
        if not self.complete:
            raise ValueError(f"还缺 {len(self.missing())} 块")
        data = b"".join(self.chunks[i] for i in range(self.total))
        data = data[: self.manifest["size"]]
        digest = hashlib.sha256(data).hexdigest()
        if digest != self.manifest["sha256"]:
            raise ValueError(f"整体校验失败：期望 {self.manifest['sha256'][:12]}… 实得 {digest[:12]}…")
        return data


# ------------------------------------------------------------------ 接收循环
def receive(screen: Any, timeout: float = 600.0, on_progress=None,
            settle: float = 0.0) -> bytes:
    """持续扫屏，直到文件收齐。发送端循环播放，所以不需要回传通道。"""
    r = Reassembler()
    deadline = time.monotonic() + timeout
    frames = 0
    while time.monotonic() < deadline:
        frame = screen.grab()
        frames += 1
        r.fill_from(decode_frame(frame))
        if on_progress and frames % 20 == 0:
            on_progress(r, frames)
        if r.complete:
            return r.assemble()
        if settle:
            time.sleep(settle)
    raise TimeoutError(
        f"光学接收超时（扫了 {frames} 帧，收齐 {r.have}/{r.total or '?'} 块）"
    )
