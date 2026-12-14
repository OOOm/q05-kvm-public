"""
macOS 原生 OCR（Vision framework），完全离线、不需要装 tesseract。

为什么用 Vision 而不是 tesseract:
- 系统自带，零额外依赖，不联网
- 中英混排识别质量明显更好，适合读聊天窗口
- 自带版面信息（每个文本框的归一化坐标），做精确裁切/定位很方便

已在 Apple Silicon + macOS 26 上验证：`<` `>` `|` 这类符号也能稳定识别，
所以用它做哨兵协议是靠谱的。
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import Quartz
import Vision
from Foundation import NSData


@dataclass
class TextBox:
    text: str
    confidence: float
    # 归一化坐标，原点左下角：(x0, y0, x1, y1)
    x0: float
    y0: float
    x1: float
    y1: float


def _to_cgimage(bgr: np.ndarray) -> Quartz.CGImageRef:
    """numpy BGR -> CGImage。"""
    rgb = bgr[:, :, ::-1]
    rgb = np.ascontiguousarray(rgb)
    h, w, _ = rgb.shape
    data = rgb.tobytes()
    provider = Quartz.CGDataProviderCreateWithCFData(
        NSData.dataWithBytes_length_(data, len(data))
    )
    return Quartz.CGImageCreate(
        w, h, 8, 24, w * 3,
        Quartz.CGColorSpaceCreateDeviceRGB(),
        Quartz.kCGImageAlphaNone,
        provider,
        None,
        False,
        Quartz.kCGRenderingIntentDefault,
    )


def recognize(
    bgr: np.ndarray,
    languages: tuple[str, ...] = ("zh-Hans", "en-US"),
    fast: bool = False,
) -> list[TextBox]:
    """识别整张图，返回按阅读顺序（上→下、左→右）排好的文本框。"""
    cg = _to_cgimage(bgr)
    req = Vision.VNRecognizeTextRequest.alloc().init()
    req.setRecognitionLevel_(
        Vision.VNRequestTextRecognitionLevelFast
        if fast
        else Vision.VNRequestTextRecognitionLevelAccurate
    )
    req.setRecognitionLanguages_(list(languages))
    req.setUsesLanguageCorrection_(False)  # 关掉纠错，避免把哨兵"纠正"坏

    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg, None)
    ok, err = handler.performRequests_error_([req], None)
    if not ok:
        raise RuntimeError(f"Vision OCR 失败: {err}")

    boxes: list[TextBox] = []
    for obs in req.results() or []:
        cand = obs.topCandidates_(1)
        if not cand:
            continue
        c = cand[0]
        bb = obs.boundingBox()
        boxes.append(
            TextBox(
                text=str(c.string()),
                confidence=float(c.confidence()),
                x0=float(bb.origin.x),
                y0=float(bb.origin.y),
                x1=float(bb.origin.x + bb.size.width),
                y1=float(bb.origin.y + bb.size.height),
            )
        )
    # 归一化坐标原点在左下，所以 y 大的在上面
    boxes.sort(key=lambda b: (-round(b.y1, 3), b.x0))
    return boxes


def recognize_text(bgr: np.ndarray, **kw) -> str:
    """识别并拼成多行文本（每行一个文本框）。"""
    return "\n".join(b.text for b in recognize(bgr, **kw))


def crop(bgr: np.ndarray, region: tuple[int, int, int, int]) -> np.ndarray:
    """region = (x, y, w, h) 像素坐标。"""
    x, y, w, h = region
    return bgr[max(0, y): y + h, max(0, x): x + w]


def find_text(bgr: np.ndarray, needle: str, **kw) -> TextBox | None:
    """在画面里找包含 needle 的文本框（大小写敏感的子串匹配）。"""
    for b in recognize(bgr, **kw):
        if needle in b.text:
            return b
    return None


def normalize(text: str) -> str:
    """把 OCR 输出的空白归一化，方便比对和做哨兵匹配。"""
    return " ".join(text.split())
