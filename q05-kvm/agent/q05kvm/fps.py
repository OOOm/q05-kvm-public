"""AVFoundation 帧率策略：纯标准库，不 import AVFoundation。

把「区间怎么选、到端点怎么取时长、多少算不健康」从 pyobjc 胶水里抠出来，
让 avf.py 与 video.py 共用同一份逻辑，也方便离线单测。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

EPS = 0.5


@dataclass(frozen=True)
class RateChoice:
    index: int          # 选中区间在传入列表里的下标
    fps: float          # 将要配置的帧率（一定是该区间的某个端点）
    requested: float
    mode: str           # "exact" | "clamped_up" | "clamped_down"


@dataclass(frozen=True)
class WatchdogDecision:
    action: str         # "ok" | "heal" | "backoff"
    failures: int       # 连续不健康窗口计数
    threshold: float


def choose_frame_rate(ranges: Sequence[tuple[float, float]],
                      requested: float, eps: float = EPS) -> RateChoice | None:
    """按设备列出的区间选一个端点帧率。

    顺序：端点精确命中 → 包含请求的区间里最近端点 → 全局最近端点。
    等距取低端；只返回区间端点，绝不凑 CMTime 中间值。
    """
    pairs = [(float(lo), float(hi), i) for i, (lo, hi) in enumerate(ranges)]
    if not pairs:
        return None
    req = float(requested)

    def mode_of(endpoint: float) -> str:
        if abs(endpoint - req) <= eps:
            return "exact"
        return "clamped_up" if endpoint > req else "clamped_down"

    # 1) 精确命中（可能来自任意区间的任意端点）。
    exact: tuple[float, float, int] | None = None
    for lo, hi, i in pairs:
        for endpoint in (lo, hi):
            if abs(endpoint - req) <= eps:
                key = (abs(endpoint - req), endpoint, i)
                if exact is None or key < (abs(exact[0] - req), exact[0], exact[2]):
                    exact = (endpoint, mode_of(endpoint), i)
    if exact is not None:
        return RateChoice(exact[2], exact[0], req, exact[1])

    # 2) 包含请求的区间：取区间内最近端点。
    containing: tuple[float, str, int] | None = None
    for lo, hi, i in pairs:
        if not (lo - eps <= req <= hi + eps):
            continue
        endpoint = min((lo, hi), key=lambda e: (abs(e - req), e))
        key = (abs(endpoint - req), endpoint, i)
        if containing is None or key < (abs(containing[0] - req),
                                       containing[0], containing[2]):
            containing = (endpoint, mode_of(endpoint), i)
    if containing is not None:
        return RateChoice(containing[2], containing[0], req, containing[1])

    # 3) 所有区间之外（含区间之间的空隙）：全局最近端点，等距取低。
    endpoint, i = min(((e, i) for lo, hi, i in pairs for e in (lo, hi)),
                      key=lambda pair: (abs(pair[0] - req), pair[0], pair[1]))
    return RateChoice(i, endpoint, req, mode_of(endpoint))


def duration_kind(choice: RateChoice, lo: float, hi: float,
                  eps: float = EPS) -> str:
    """返回 "min"（用 minFrameDuration，对应区间 hi）或 "max"（对应 lo）。"""
    if abs(choice.fps - hi) <= eps:
        return "min"
    if abs(choice.fps - lo) <= eps:
        return "max"
    # 正常不会走到这里；兜底按距离最近的端点选。
    return "min" if abs(choice.fps - hi) <= abs(choice.fps - lo) else "max"


def health_threshold(configured_fps: float) -> float:
    """低于这个值判不健康：配置帧率的 75%，并有 5fps 绝对地板。"""
    return max(5.0, 0.75 * float(configured_fps))


def is_healthy(measured_fps: float, configured_fps: float) -> bool:
    return float(measured_fps) >= health_threshold(configured_fps)


def watchdog_step(measured: float, configured: float,
                  failures: int, max_heals: int = 3) -> WatchdogDecision:
    """watchdog 一轮（一个 2s 采样窗口）的纯决策。

    连续不健康窗口先 heal max_heals 次，再进入 backoff（不再重设，等 60s）；
    只要有一轮健康就清零。
    """
    threshold = health_threshold(configured)
    if float(measured) >= threshold:
        return WatchdogDecision("ok", 0, threshold)
    count = failures + 1
    action = "heal" if count <= max_heals else "backoff"
    return WatchdogDecision(action, count, threshold)


def fps_status(requested: float, effective: float, configured: float,
               measured: float) -> dict:
    """统一字段，供启动日志与 /status 复用。"""
    return {
        "fps_requested": float(requested),
        "fps_effective": float(effective),
        "fps_configured": float(configured),
        "fps_actual": float(measured),
        "fps_clamped": abs(float(effective) - float(requested)) > EPS,
    }
