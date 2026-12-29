# -*- coding: utf-8 -*-
"""重新生成 v2 / UX 主程序的托盘菜单汉化 exe。

原理：AutoHotkey 主程序把托盘菜单文本以 UTF-16LE 存在两处——
  1) script_menu.cpp 的 sItems[] 静态字符串表（BarBreak 之后的一串 NUL 分隔字符串）；
  2) resources/AutoHotkey.rc 的菜单/对话框资源（IDR_MENU_MAIN、错误框按钮等）。
本脚本按与 1.0.3 相同的映射做定长原地替换：中文串较短，剩余槽位补 0x0000，
文件大小不变。已用 2.0.33 的旧备份 + 旧补丁验证过可逐字节复现。

用法（在 AHK_Localizer_App 目录下）：
    python tools/tray-patch/patch_tray.py [安装目录] [输出目录]

默认安装目录 C:\\Program Files\\AutoHotkey，输出目录 res\\tray\\patched。
v1.1.37.02 与 Compiler\\Ahk2Exe.exe 的补丁沿用旧文件（本版本未变化，不在此重生成）。
"""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INSTALL = Path(r"C:\Program Files\AutoHotkey")
DEFAULT_OUT = ROOT / "res" / "tray" / "patched"

# 映射自旧版汉化（2.0.33）；key 为英文原文，value 为中文
STATIC_MAP = {
    "&Open": "&打开",
    "&Help": "&帮助",
    "&Window Spy": "&窗口探测器",
    "&Reload Script": "&重载脚本",
    "&Edit Script": "&编辑脚本",
    "&Suspend Hotkeys": "&挂起热键",
    "&Pause Script": "&暂停脚本",
    "E&xit": "&退出",
}

# (前缀码元, 原文, 生成替换后的码元)
PREFIXED = [
    ([0xFF78], "&Reload Script", lambda old: _u16("&重载脚本") + [0] * (len(old) - 5)),
    ([0xFF79], "&Edit Script", lambda old: _u16("&编辑脚本") + [0] * (len(old) - 5)),
    ([0xFF7A], "&Window Spy", lambda old: _u16("&窗口探测器") + [0] * (len(old) - 6)),
    ([0xFF7B], "&Pause Script", lambda old: _u16("&暂停脚本") + [0] * (len(old) - 5)),
    ([0xFF7C], "&Suspend Hotkeys", lambda old: _u16("&挂起热键") + [0] * (len(old) - 5)),
    ([0x0080, 0xFF7D], "E&xit", lambda old: _u16("&退出") + [0] * (len(old) - 3)),
    ([0x0090], "&Help", lambda old: _u16("&帮助") + [0] * (len(old) - 3)),
    ([0xFFFF, 0x0080], "&Help", lambda old: _u16("&帮助") + [0] * (len(old) - 3)),
    ([0xFFFF, 0x0080], "E&xitApp", lambda old: _u16("&退出") + [0, 0] + _u16("App")),
]

# (安装目录内相对路径, res/tray/patched 内文件名)
TARGETS = [
    (r"UX\AutoHotkeyUX.exe", "UX__AutoHotkeyUX.exe"),
    (r"v2\AutoHotkey64.exe", "v2__AutoHotkey64.exe"),
    (r"v2\AutoHotkey.exe", "v2__AutoHotkey.exe"),      # 2.0.35 起为指向 AutoHotkey64.exe 的符号链接
    (r"v2\AutoHotkey32.exe", "v2__AutoHotkey32.exe"),
    (r"v2\AutoHotkey64_UIA.exe", "v2__AutoHotkey64_UIA.exe"),
    (r"v2\AutoHotkey32_UIA.exe", "v2__AutoHotkey32_UIA.exe"),
]


def _u16(s):
    return [ord(c) for c in s]


def _find_seq(hay, needle, start=0):
    n = len(needle)
    for i in range(start, len(hay) - n + 1):
        if hay[i:i + n] == needle:
            return i
    return -1


def patch(data: bytes) -> bytes:
    units = list(struct.unpack("<%dH" % (len(data) // 2), data[: len(data) // 2 * 2]))
    # 1) 静态字符串表：从 BarBreak 开始逐个 NUL 分隔 token 替换，到 E&xit 为止
    s = _find_seq(units, _u16("BarBreak"))
    if s < 0:
        raise ValueError("未找到 BarBreak 静态菜单表（可能不是 UTF-16LE 的 v2/UX exe）")
    i, replaced = s, 0
    while i < len(units):
        j = i
        while j < len(units) and units[j] != 0:
            j += 1
        if j > i:
            tok = "".join(chr(u) for u in units[i:j])
            if tok in STATIC_MAP:
                nu = _u16(STATIC_MAP[tok])
                if len(nu) > j - i:
                    raise ValueError("译文过长: %s" % tok)
                units[i:j] = nu + [0] * (j - i - len(nu))
                replaced += 1
            if tok == "E&xit":
                break
        i = j + 1
    if replaced != 8:
        raise ValueError("静态表替换数量异常: %d（期望 8）" % replaced)

    # 2) 带前缀码元的菜单模板 / 对话框按钮字符串
    for prefix, old, builder in PREFIXED:
        pat = prefix + _u16(old)
        new_tail = builder(_u16(old))
        pos = 0
        while True:
            k = _find_seq(units, pat, pos)
            if k < 0:
                break
            units[k + len(prefix): k + len(prefix) + len(new_tail)] = new_tail
            pos = k + len(pat)
    return struct.pack("<%dH" % len(units), *units)


def main():
    install = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_INSTALL
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_OUT
    out.mkdir(parents=True, exist_ok=True)
    for rel, name in TARGETS:
        src = install / rel
        data = src.read_bytes()
        new = patch(data)
        if len(new) != len(data):
            raise SystemExit("大小变化，拒绝写入: " + rel)
        (out / name).write_bytes(new)
        ndiff = sum(1 for a, b in zip(data, new) if a != b)
        print(f"{rel} -> {name}  OK ({len(new)} 字节, 变更 {ndiff} 字节)")


if __name__ == "__main__":
    main()