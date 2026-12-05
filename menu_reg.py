r"""AutoHotkey .ahk 右键菜单：汉化 + 折叠为级联子菜单（HKCU 覆盖层，免管理员权限）。

设计要点（微软 ExtendedSubCommandsKey 标准结构）：
- 只写 HKCU\Software\Classes\AutoHotkeyScript\shell，不动 HKLM，回滚可完全还原。
- 父项 AHKMenu：MUIVerb 显示名、Icon 图标、默认值留空（设了会被当成普通动词渲染成粗体）；
  同名 ExtendedSubCommandsKey 字符串值 + 同名子键树并存，Explorer 才识别为级联（可悬停展开）。
- 子项键名用数字前缀 1..4 控制显示顺序（注册表子键按名字排序）。
- 顶层保留两项：Open（运行脚本，MUIVerb 汉化，排第一）、RunAs（以管理员身份运行，系统原样）；
  二者不隐藏、不进子菜单。
- 备份：写幂等“撤销脚本”reg（删除型），任何状态下生成都干净，避免回滚污染。
"""
import ctypes
import os
import subprocess
import winreg

SHELL = r"Software\Classes\AutoHotkeyScript\shell"
PARENT = "AHKMenu"
# ExtendedSubCommandsKey 是子键（不是值），其下 Shell\<cmd>\command
SUBKEY = PARENT + "\\ExtendedSubCommandsKey\\Shell"

# (原 verb, 中文显示名, 子项键名)  —— 数字前缀控制二级菜单顺序
VERBS = [
    ("UIAccess",    "使用 UI 访问权限运行", "1"),
    ("edit",        "编辑脚本",             "2"),
    ("Compile",     "编译脚本",             "3"),
    ("Compile-Gui", "编译脚本（GUI）...",   "4"),
]
# 顶层保留：Open 汉化为“运行脚本”排第一；RunAs 系统原样。二者不隐藏、不进子菜单。
KEEP = (("Open", "运行脚本"), ("RunAs", None))


def _cmd_of(verb):
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,
                            r"AutoHotkeyScript\shell\%s\command" % verb) as k:
            return winreg.QueryValueEx(k, "")[0]
    except OSError:
        return None


def _notify():
    """通知 Explorer 刷新文件关联（SHCNE_ASSOCCHANGED）。"""
    try:
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
    except Exception:  # noqa: BLE001
        pass


def is_zh():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, SHELL + "\\" + PARENT):
            return True
    except OSError:
        return False


def backup(backup_reg):
    """写一份幂等的“撤销汉化”reg（删除型），任何状态下生成都干净。"""
    os.makedirs(os.path.dirname(backup_reg), exist_ok=True)
    lines = ["Windows Registry Editor Version 5.00", "",
             "[-HKEY_CURRENT_USER\\%s\\%s]" % (SHELL, PARENT)]
    stale_sids = tuple(v[2] for v in VERBS) + (
        "Open", "RunAs", "UIAccess", "Edit", "Compile", "CompileGui", "Run", "Admin")
    for sid in stale_sids:
        lines.append("[-HKEY_CURRENT_USER\\%s\\AHKMenu_%s]" % (SHELL, sid))
    lines.append("")
    # 清除所有折叠 verb 的 ProgrammaticAccessOnly（含旧版本可能留下者）
    all_verbs = tuple(v[0] for v in VERBS) + tuple(k[0] for k in KEEP)
    for verb in all_verbs:
        lines.append('[HKEY_CURRENT_USER\\%s\\%s]' % (SHELL, verb))
        lines.append('"ProgrammaticAccessOnly"=-')
        lines.append("")
    # Open 的 MUIVerb 汉化值也要撤销（恢复系统默认显示名）
    lines.append('[HKEY_CURRENT_USER\\%s\\Open]' % SHELL)
    lines.append('"MUIVerb"=-')
    lines.append("")
    with open(backup_reg, "w", encoding="utf-16") as f:
        f.write("\n".join(lines) + "\n")
    return True


def apply_zh():
    """把右键菜单汉化并折叠。返回 (ok, msg)。"""
    try:
        h = winreg.HKEY_CURRENT_USER
        # 0) 清理旧结构：枚举 shell 下所有 AHKMenu_* 同级残留键，再删 AHKMenu 整键
        try:
            with winreg.OpenKey(h, SHELL) as sk:
                i, stale = 0, []
                while True:
                    try:
                        name = winreg.EnumKey(sk, i)
                    except OSError:
                        break
                    if name.startswith("AHKMenu_"):
                        stale.append(name)
                    i += 1
            for name in stale:
                subprocess.run(["reg", "delete", "HKCU\\" + SHELL + "\\" + name, "/f"],
                               capture_output=True, text=True)
        except OSError:
            pass
        subprocess.run(["reg", "delete", "HKCU\\" + SHELL + "\\" + PARENT, "/f"],
                       capture_output=True, text=True)
        # 1) 隐藏折叠 verb（HKCU 覆盖层加 ProgrammaticAccessOnly）
        for verb, _, _ in VERBS:
            with winreg.CreateKey(h, SHELL + "\\" + verb) as k:
                winreg.SetValueEx(k, "ProgrammaticAccessOnly", 0, winreg.REG_SZ, "")
        # 1b) 顶层保留 verb：清除 ProgrammaticAccessOnly；Open 另设 MUIVerb 汉化
        for verb, mui in KEEP:
            subprocess.run(["reg", "delete", "HKCU\\" + SHELL + "\\" + verb,
                            "/v", "ProgrammaticAccessOnly", "/f"],
                           capture_output=True, text=True)
            if mui:
                with winreg.CreateKey(h, SHELL + "\\" + verb) as k:
                    winreg.SetValueEx(k, "MUIVerb", 0, winreg.REG_SZ, mui)
        # 2) 父级联菜单：MUIVerb 显示名（默认值留空→不粗体）+ 保留 Icon
        parent = SHELL + "\\" + PARENT
        with winreg.CreateKey(h, parent) as k:
            winreg.SetValueEx(k, "MUIVerb", 0, winreg.REG_SZ, "AutoHotkey 脚本")
            winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ,
                              r"C:\Program Files\AutoHotkey\UX\AutoHotkeyUX.exe,0")
            # 同名 REG_SZ 值：指向自身的相对 HKCR 路径（微软 Step2 要求），
            # 与下面同名子键树（Step3）并存，Explorer 才识别为级联。
            winreg.SetValueEx(k, "ExtendedSubCommandsKey", 0, winreg.REG_SZ,
                              SHELL.replace("Software\\Classes\\", "") + "\\" +
                              PARENT + "\\ExtendedSubCommandsKey")
        # 3) ExtendedSubCommandsKey【子键】+ Shell\<数字前缀>\command 定义子动词
        for verb, zh, sid in VERBS:
            cmd = _cmd_of(verb)
            sub = SHELL + "\\" + SUBKEY + "\\" + sid
            with winreg.CreateKey(h, sub) as k:
                winreg.SetValueEx(k, "MUIVerb", 0, winreg.REG_SZ, zh)
            if cmd:
                with winreg.CreateKey(h, sub + "\\command") as k:
                    winreg.SetValueEx(k, "", 0, winreg.REG_SZ, cmd)
        _notify()
        return True, "右键菜单已汉化：「运行脚本」「以管理员身份运行」置顶，其余 4 项折叠按顺序排列"
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def restore(backup_reg):
    """从备份还原注册表。先清掉本模块创建/覆盖的键与值，再导入备份。"""
    if not backup_reg or not os.path.isfile(backup_reg):
        return False, "没有注册表备份文件"
    subprocess.run(["reg", "delete", "HKCU\\" + SHELL + "\\" + PARENT, "/f"],
                   capture_output=True, text=True)
    for verb in tuple(v[0] for v in VERBS) + tuple(k[0] for k in KEEP):
        subprocess.run(["reg", "delete", "HKCU\\" + SHELL + "\\" + verb,
                        "/v", "ProgrammaticAccessOnly", "/f"],
                       capture_output=True, text=True)
    subprocess.run(["reg", "delete", "HKCU\\" + SHELL + "\\Open",
                    "/v", "MUIVerb", "/f"], capture_output=True, text=True)
    r = subprocess.run(["reg", "import", backup_reg], capture_output=True, text=True)
    _notify()
    if r.returncode == 0:
        return True, "右键菜单注册表已还原"
    return False, (r.stderr or r.stdout or "reg import 失败").strip()
