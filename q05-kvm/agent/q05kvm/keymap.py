"""
ASCII -> USB HID Usage ID (Keyboard/Keypad page 0x07) 映射。

只覆盖 US 布局下的可打印 ASCII 与常用控制键 —— 这是 agent 打字够用的范围。
中文/emoji 打不了：HID 键盘是按"物理键"上报的，没有输入法参与。
需要中文就走剪贴板方案（见 README 的"输入中文"一节）。
"""

from __future__ import annotations

# ---------------------------------------------------------------- 具名键
NAMED = {
    "enter": 0x28, "return": 0x28,
    "esc": 0x29, "escape": 0x29,
    "backspace": 0x2A,
    "tab": 0x2B,
    "space": 0x2C, " ": 0x2C,
    "capslock": 0x39,
    "printscreen": 0x46,
    "scrolllock": 0x47,
    "pause": 0x48,
    "insert": 0x49, "home": 0x4A, "pageup": 0x4B,
    "delete": 0x4C, "del": 0x4C, "end": 0x4D, "pagedown": 0x4E,
    "right": 0x4F, "left": 0x50, "down": 0x51, "up": 0x52,
    "numlock": 0x53,
    "menu": 0x65,
    "f1": 0x3A, "f2": 0x3B, "f3": 0x3C, "f4": 0x3D,
    "f5": 0x3E, "f6": 0x3F, "f7": 0x40, "f8": 0x41,
    "f9": 0x42, "f10": 0x43, "f11": 0x44, "f12": 0x45,
}

# ---------------------------------------------------------------- 修饰键
MODIFIERS = {
    "ctrl": 0x01, "control": 0x01, "lctrl": 0x01,
    "shift": 0x02, "lshift": 0x02,
    "alt": 0x04, "lalt": 0x04, "option": 0x04,
    "win": 0x08, "meta": 0x08, "cmd": 0x08, "super": 0x08, "gui": 0x08,
    "rctrl": 0x10, "rshift": 0x20, "ralt": 0x40,
}

# ---------------------------------------------------------------- 字符表
# ch -> (usage_id, needs_shift)
_CHARS: dict[str, tuple[int, bool]] = {}

# 字母
for i, c in enumerate("abcdefghijklmnopqrstuvwxyz"):
    _CHARS[c] = (0x04 + i, False)
    _CHARS[c.upper()] = (0x04 + i, True)

# 数字
for i, c in enumerate("1234567890"):
    _CHARS[c] = (0x1E + i, False)

# 不需要 shift 的符号
for c, code in {
    "-": 0x2D, "=": 0x2E, "[": 0x2F, "]": 0x30, "\\": 0x31,
    ";": 0x33, "'": 0x34, "`": 0x35, ",": 0x36, ".": 0x37, "/": 0x38,
    " ": 0x2C, "\n": 0x28, "\t": 0x2B,
}.items():
    _CHARS[c] = (code, False)

# 需要 shift 的符号
for c, code in {
    "!": 0x1E, "@": 0x1F, "#": 0x20, "$": 0x21, "%": 0x22,
    "^": 0x23, "&": 0x24, "*": 0x25, "(": 0x26, ")": 0x27,
    "_": 0x2D, "+": 0x2E, "{": 0x2F, "}": 0x30, "|": 0x31,
    ":": 0x33, '"': 0x34, "~": 0x35, "<": 0x36, ">": 0x37, "?": 0x38,
}.items():
    _CHARS[c] = (code, True)


def char_to_hid(ch: str) -> tuple[int, bool]:
    """返回 (usage_id, needs_shift)。不支持的字符抛 ValueError。"""
    try:
        return _CHARS[ch]
    except KeyError:
        raise ValueError(f"暂不支持的字符: {ch!r} (U+{ord(ch):04X})") from None


def resolve_key(name: str) -> int:
    """把 'enter' / 'a' / 'f5' / 'F5' 解析成 usage_id。"""
    k = name.strip().lower()
    if k in NAMED:
        return NAMED[k]
    if len(k) == 1:
        return char_to_hid(name if name.isupper() else k)[0]
    raise ValueError(f"未知按键: {name!r}")


def parse_combo(combo: str) -> tuple[int, int]:
    """解析 'ctrl+alt+delete' 这类组合键，返回 (modifiers, usage_id)。

    最后一段是主键，前面都是修饰键。
    """
    parts = [p.strip() for p in combo.split("+") if p.strip()]
    if not parts:
        raise ValueError("空的组合键")

    mods = 0
    main: int | None = None
    for i, p in enumerate(parts):
        low = p.lower()
        is_last = i == len(parts) - 1
        if low in MODIFIERS and not is_last:
            mods |= MODIFIERS[low]
        elif low in MODIFIERS and is_last and len(parts) == 1:
            # 单独按修饰键（例如只按 win 打开开始菜单）
            mods |= MODIFIERS[low]
            main = 0x00
        else:
            main = resolve_key(p)

    if main is None:
        raise ValueError(f"组合键缺少主键: {combo!r}")
    return mods, main
