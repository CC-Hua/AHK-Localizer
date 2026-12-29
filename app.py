# -*- coding: utf-8 -*-
"""
AutoHotkey 汉化一体化桌面应用
「GUI 界面脚本汉化」与「托盘菜单汉化」两个模块已合并为单一页面、一套操作：
一次备份/注入/回滚/校验/状态同时作用于两个模块的所有文件。
所有资源内置，PyInstaller 打包后可独立运行。
"""
import os
import sys
import shutil
import hashlib
import threading
import queue
from pathlib import Path

import menu_reg  # 右键菜单汉化+折叠（HKCU 注册表，独立于目标目录文件）

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

DEFAULT_TARGET = os.environ.get("AHK_TARGET", r"C:\Program Files\AutoHotkey")


def res_base() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "res"
    return Path(__file__).resolve().parent / "res"


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def parse_manifest(path: Path):
    """返回 [(src_name_in_res, relative_target_path), ...]"""
    items = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        if "|" in line:
            src, dst = line.split("|", 1)
            items.append((src.strip(), dst.strip()))
        else:
            items.append((Path(line).name, line))
    return items


# 受控文件清单（用于判断某目录是否为 AHK 安装目录，并按命中数打分）
_MARKERS = ["UX\\AutoHotkeyUX.exe", "v2\\AutoHotkey64.exe", "Compiler\\Ahk2Exe.exe",
            "v2\\AutoHotkey32.exe", "v2\\AutoHotkey64_UIA.exe",
            "v1.1.37.02\\AutoHotkeyU64.exe", "v1.1.37.02\\AutoHotkeyU32.exe"]


def _round_rect(canvas, x1, y1, x2, y2, r=10, **kw):
    """在 Canvas 上绘制圆角矩形（用平滑多边形近似）。"""
    pts = [x1+r, y1, x2-r, y1, x2, y1, x2, y1+r,
           x2, y2-r, x2, y2, x2-r, y2, x1+r, y2,
           x1, y2, x1, y2-r, x1, y1+r, x1, y1]
    return canvas.create_polygon(pts, smooth=True, **kw)


def _card(parent, title, subtitle, color, symbol, command, width=214, height=76):
    """截图的卡片式按钮：彩色圆角图标 + 粗体标题 + 灰色副标题。"""
    c = tk.Canvas(parent, width=width, height=height, bg="white",
                  highlightthickness=1, highlightbackground="#E3E6EA", cursor="hand2")
    _round_rect(c, 2, 2, width-2, height-2, r=11, fill="white", outline="")
    _round_rect(c, 15, 17, 65, 67, r=13, fill=color, outline="")
    c.create_text(40, 42, text=symbol, fill="white",
                  font=("Segoe UI Symbol", 23, "bold"))
    c.create_text(79, 32, text=title, anchor="w", fill="#1F2937",
                  font=("Microsoft YaHei UI", 12, "bold"))
    c.create_text(79, 55, text=subtitle, anchor="w", fill="#8A94A3",
                  font=("Microsoft YaHei UI", 9))
    c.bind("<Button-1>", lambda e: command())
    return c


def _score_install(d: Path) -> int:
    """目录作为 AHK 安装目录的得分：命中的受控文件数。"""
    try:
        return sum(1 for mk in _MARKERS if (d / mk).exists())
    except OSError:
        return 0


def find_ahk_installs():
    """扫描本机，返回 [(path, score), ...]，按得分降序。"""
    found = {}

    def consider(d):
        try:
            d = Path(os.path.normpath(d))
            if d.is_dir() and _score_install(d) > 0:
                found[str(d)] = _score_install(d)
        except OSError:
            pass

    # 1) 注册表（官方安装器写入）
    try:
        import winreg
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                try:
                    with winreg.OpenKey(root, r"SOFTWARE\AutoHotkey", 0,
                                        winreg.KEY_READ | view) as k:
                        val, _ = winreg.QueryValueEx(k, "InstallDir")
                        consider(val)
                except OSError:
                    pass
    except Exception:
        pass

    # 2) 常见固定位置
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    lad = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        os.path.join(pf, "AutoHotkey"),
        os.path.join(pf86, "AutoHotkey"),
        os.path.join(lad, "Programs", "AutoHotkey"),
        r"C:\Program Files\AutoHotkey",
    ]
    for c in candidates:
        consider(c)

    # 3) 快速扫一层 Program Files 下的 AutoHotkey* 目录
    for root_dir in {pf, pf86}:
        try:
            for name in os.listdir(root_dir):
                if name.lower().startswith("autohotkey"):
                    consider(os.path.join(root_dir, name))
        except OSError:
            pass

    return sorted(found.items(), key=lambda kv: -kv[1])


class Module:
    def __init__(self, key, label, res_sub):
        self.key = key
        self.label = label
        self.res_dir = res_base() / res_sub
        self.backup_dir = app_dir() / "backup"   # 两模块共用一个备份目录
        self.manifest = self.res_dir / "manifest.txt"


MODULES = [
    Module("gui", "GUI脚本", "gui"),
    Module("tray", "托盘菜单", "tray"),
    Module("help", "帮助文档", "help"),
]


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("AutoHotkey一键汉化工具")
        root.geometry("1120x740")  # 占位，稍后按内容自适应调整

        self.FONT = ("Microsoft YaHei UI", 11)
        self.FONT_BOLD = ("Microsoft YaHei UI", 11, "bold")
        self.FONT_TITLE = ("Microsoft YaHei UI", 16, "bold")
        style = ttk.Style(root)
        style.configure(".", font=self.FONT)
        style.configure("TButton", font=self.FONT, padding=5)
        style.configure("TLabel", font=self.FONT)
        style.configure("TEntry", font=self.FONT)
        style.configure("Target.TEntry", font=("Microsoft YaHei UI", 13))

        self.target = tk.StringVar(value=DEFAULT_TARGET)
        self.msgq = queue.Queue()
        self._build_ui()
        self._poll_log()
        # 启动后：默认目录无效则自动定位（不再自动备份，备份由用户手动触发）
        self.root.after(300, self._startup_locate)

    def _startup_locate(self):
        target = Path(self.target.get().strip())
        if not target.is_dir() or _score_install(target) == 0:
            self.logline("[定位] 默认目录无效或不完整，自动扫描安装目录…")
            if not self.auto_locate(silent=True):
                self.logline("[定位] 自动扫描未找到，请手动选择目录")
                self.log_overview()
            return
        self.logline(f"[定位] 默认目录有效：{self.target.get()}")
        self.log_overview()

    def _build_ui(self):
        # 画布整体浅灰背景，贴近截图风格
        self.root.configure(bg="#F4F6F9")

        # ---- 顶部：标题 + 副标题 + 目标目录 ----
        top = tk.Frame(self.root, bg="#F4F6F9")
        top.pack(side="top", fill="x", padx=14, pady=(10, 4))
        ttl = tk.Frame(top, bg="#F4F6F9")
        ttl.pack(side="left", fill="x", expand=True)
        tk.Label(ttl, text="AutoHotkey一键汉化工具", bg="#F4F6F9",
                 font=("Microsoft YaHei UI", 17, "bold"), fg="#1F2937").pack(anchor="w")
        tk.Label(ttl, text="扁平化控制面板 · 一键完成备份 / 注入 / 回滚 / 校验（含右键菜单）",
                 bg="#F4F6F9", font=self.FONT, fg="#7A8494").pack(anchor="w", pady=(2, 0))

        # ---- 卡片式操作区：2×2 大按钮 ----
        cards = tk.Frame(self.root, bg="#F4F6F9")
        cards.pack(side="top", fill="x", padx=14, pady=(10, 8))
        specs = [
            ("1 一键备份", "保存原版，可随时回滚", "#2E86DE", "⬇", "backup"),
            ("2 一键注入", "写入汉化，注入前查备份", "#27AE60", "✓", "inject"),
            ("3 一键回滚", "还原原版，撤销汉化", "#F39C12", "⬆", "rollback"),
            ("4 一键校验", "比对当前文件状态", "#8E44AD", "◎", "verify"),
        ]
        for idx, (t, s, col, sym, act) in enumerate(specs):
            _card(cards, t, s, col, sym,
                  lambda a=act: self.run_action(a)).grid(row=idx // 2, column=idx % 2,
                                                        sticky="ew",
                                                        padx=(0, 10) if idx % 2 == 0 else (0, 0),
                                                        pady=(0, 8))
        cards.columnconfigure(0, weight=1)
        cards.columnconfigure(1, weight=1)

        # ---- 目标目录：卡片下方，与卡片同宽 ----
        dirrow = tk.Frame(self.root, bg="#F4F6F9")
        dirrow.pack(side="top", fill="x", padx=14, pady=(2, 4))
        tk.Label(dirrow, text="目标目录：", bg="#F4F6F9",
                 font=("Microsoft YaHei UI", 13, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Entry(dirrow, textvariable=self.target, style="Target.TEntry").grid(row=0, column=1, sticky="ew", padx=(4, 0), ipady=3)
        dirrow.columnconfigure(1, weight=1)

        # ---- 功能按钮行：目标目录下方，四等分与卡片同宽 ----
        btnrow = tk.Frame(self.root, bg="#F4F6F9")
        btnrow.pack(side="top", fill="x", padx=14, pady=(2, 2))
        for i, (txt, cmd) in enumerate([
            ("刷新日志", self.log_overview), ("关于", self.show_about),
            ("自动定位", self.auto_locate), ("选择目录…", self.choose_target),
        ]):
            ttk.Button(btnrow, text=txt, command=cmd).grid(
                row=0, column=i, sticky="ew", padx=(0, 6) if i < 3 else (0, 0))
            btnrow.columnconfigure(i, weight=1)

        # ---- 状态文字：按钮行下方 ----
        status = tk.Frame(self.root, bg="#F4F6F9")
        status.pack(side="top", fill="x", padx=14, pady=(0, 4))
        self.status_var = tk.StringVar(value="状态：就绪，请点击上方操作")
        tk.Label(status, textvariable=self.status_var, bg="#F4F6F9",
                 font=self.FONT, fg="#4B5563").pack(side="left")

        # ---- 主区域：深色日志区（占满剩余空间，显示概览/详情/报告）----
        bottom = tk.Frame(self.root, bg="#F4F6F9")
        bottom.pack(side="top", fill="both", expand=True, padx=14, pady=(0, 2))
        tk.Label(bottom, text="日志（初始化概览 / 执行详情 / 结果报告）", bg="#F4F6F9",
                 font=self.FONT_BOLD, fg="#1F2937").pack(anchor="w")
        logbox = tk.Frame(bottom, bg="#20242B")
        logbox.pack(fill="both", expand=True)
        self.log = tk.Text(logbox, width=56, height=20, wrap="none", font=("Consolas", 11),
                           bg="#20242B", fg="#D7DEE8", insertbackground="#D7DEE8",
                           relief="flat", borderwidth=0)
        self.log.pack(fill="both", side="left", expand=True, padx=(8, 0), pady=6)
        lsb = tk.Scrollbar(logbox, command=self.log.yview)
        lsb.pack(fill="y", side="right")
        self.log.configure(yscrollcommand=lsb.set)

        # ---- 右下角版本号 ----
        tk.Label(self.root, text="v1.0.3b01", bg="#F4F6F9", fg="#9AA3B0",
                 font=("Microsoft YaHei UI", 9)).pack(side="bottom", anchor="e", padx=18, pady=(0, 6))

        # ---- 按内容自适应窗口大小 ----
        self.root.update_idletasks()
        need_w = self.root.winfo_reqwidth() + 12
        need_h = self.root.winfo_reqheight() + 8
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        w = min(max(need_w, 470), sw - 40)
        h = min(max(need_h, 540), sh - 60)
        self.root.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
        self.root.minsize(min(w, 470), min(h, 540))

    # ---------- helpers ----------
    def show_about(self):
        win = tk.Toplevel(self.root)
        win.title("关于")
        win.resizable(False, False)
        win.transient(self.root)
        try:
            win.grab_set()
        except Exception:
            pass
        _ico = res_base().parent / "app.ico"
        if _ico.exists():
            try:
                win.iconbitmap(str(_ico))
            except Exception:
                pass
        body = ttk.Frame(win, padding=(24, 20))
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="AutoHotkey一键汉化工具",
                  font=("Microsoft YaHei UI", 15, "bold")).pack(anchor="w")
        lines = [
            "",
            "功能说明",
            "· 单页操作：备份 / 注入 / 回滚 / 校验 一次处理全部 32 个文件",
            "· 帮助文档：v1/v2 的 AutoHotkey.chm 替换为官方社区简体中文版",
            "· 右键菜单：同步汉化并折叠为「AutoHotkey 脚本」子菜单",
            "· Compiler\\Ahk2Exe.exe 为界面 + 托盘超集汉化版",
            "  （基于官方 1.1.37.02a2 源码重编译）",
            "· 自动定位安装目录；注入前强制检查备份，保证可回滚",
            "· 仅修改所选目录内的受控文件；备份保存在程序目录 backup\\ 下",
            "",
            "适配版本",
            "· AutoHotkey v2.0.35（UX 启动器 / v2 主程序与 UIA / 32 位版 / 托盘菜单）",
            "· AutoHotkey v1.1.37.02（U64 / U32 / A32 及其 UIA 版托盘菜单）",
            "· Compiler\\Ahk2Exe.exe 1.1.37.02a2（界面 + 托盘汉化）",
            "· 17 个汉化脚本（7 个 ui-* GUI + 10 个安装/启动/关联脚本）",
            "· 帮助文档：v1 中文 CHM=1.1.37.02；v2 中文 CHM=2.0.19（社区翻译版，略滞后）",
        ]
        for t in lines:
            ttk.Label(body, text=t,
                      foreground="#1a1a1a" if t == "功能说明" else "#333",
                      font=self.FONT_BOLD if t == "功能说明" else self.FONT,
                      justify="left").pack(anchor="w")
        sep = ttk.Separator(body)
        sep.pack(fill="x", pady=(10, 8))
        dis = [
            "免责声明",
            "· 本工具为非官方第三方辅助程序，与 AutoHotkey 官方无关；",
            "· 汉化会修改目标目录内的原版文件并使 exe 数字签名失效，",
            "  可能触发杀毒软件提示或影响自动更新，风险请自行评估；",
            "· 注入前请务必确认已生成备份（工具会在缺备份时阻止注入）；",
            "· 因使用本工具造成的任何数据丢失或软件异常，由使用者自行承担；",
            "· 右键菜单汉化/还原写入 HKCU 注册表（免管理员权限），随备份一并保存，可回滚；",
            "· 如需恢复，请使用 [3 回滚] 从 backup\\ 目录还原原版文件与右键菜单。",
        ]
        for t in dis:
            ttk.Label(body, text=t,
                      foreground="#1a1a1a" if t == "免责声明" else "#8a4a00",
                      font=self.FONT_BOLD if t == "免责声明" else self.FONT,
                      justify="left").pack(anchor="w")
        ttk.Button(body, text="确定", width=10, command=win.destroy).pack(pady=(14, 0))
        # 居中于主窗口
        win.update_idletasks()
        self.root.update_idletasks()
        x = self.root.winfo_x() + (self.root.winfo_width() - win.winfo_width()) // 2
        y = self.root.winfo_y() + (self.root.winfo_height() - win.winfo_height()) // 2
        win.geometry(f"+{x}+{y}")

    def auto_locate(self, silent=False):
        """扫描本机定位 AHK 安装目录。silent=True 用于启动时自动尝试。"""
        results = find_ahk_installs()
        if not results:
            if not silent:
                messagebox.showinfo(
                    "未找到 AutoHotkey",
                    "未能自动定位 AutoHotkey 安装目录。\n"
                    "已检查：注册表、Program Files、%LOCALAPPDATA%\\Programs。\n"
                    "请手动点击「选择目录…」指定。")
            return False
        best, score = results[0]
        cur = self.target.get().strip()
        if os.path.normpath(cur).lower() == best.lower():
            self.logline(f"[定位] 当前目录已是最佳匹配：{best}（命中 {score} 项）")
            return True
        self.target.set(best)
        if len(results) > 1:
            others = "、".join(f"{p}（{s}）" for p, s in results[1:4])
            self.logline(f"[定位] 找到 {len(results)} 个候选，已选 {best}（命中 {score} 项）；其他：{others}")
        else:
            self.logline(f"[定位] 已定位 AutoHotkey 安装目录：{best}（命中 {score} 项）")
        self.log_overview()
        return True

    def choose_target(self):
        d = filedialog.askdirectory(initialdir=self.target.get() or None, title="选择 AutoHotkey 安装目录")
        if d:
            self.target.set(os.path.normpath(d))
            self.logline(f"[目标] 已切换为：{self.target.get()}")
            self.log_overview()

    def logline(self, text):
        self.msgq.put(str(text))

    def _poll_log(self):
        try:
            while True:
                self.log.insert("end", self.msgq.get_nowait() + "\n")
                self.log.see("end")
        except queue.Empty:
            pass
        self.root.after(100, self._poll_log)

    def items(self, m: Module):
        try:
            return parse_manifest(m.manifest)
        except Exception as e:
            self.logline(f"[错误] 读取 manifest 失败：{e}")
            return []

    def _backup_map(self, m: Module, rel: str) -> Path:
        return m.backup_dir / rel

    def _src_in_res(self, m: Module, src_name: str, rel: str) -> Path:
        if m.key == "gui":
            return m.res_dir / "localized" / rel   # 用完整相对路径，保留 inc\ 子目录
        if m.key == "help":
            return m.res_dir / "localized" / src_name
        return m.res_dir / "patched" / src_name

    # ---------- 统一操作：一次作用于两个模块 ----------
    def run_action(self, action: str):
        target = Path(self.target.get().strip())
        if not target.exists() or not target.is_dir():
            messagebox.showwarning("目标目录无效", f"目标目录不存在：\n{target}\n请点击“选择目录”。")
            return

        # 注入前先检查备份：任一文件缺备份则弹窗提醒并停止
        if action == "inject":
            missing = []
            for m in MODULES:
                for _, rel in self.items(m):
                    if not self._backup_map(m, rel).exists():
                        missing.append(f"[{m.label}] {rel}")
            if missing:
                n = len(missing)
                preview = "\n".join(missing[:6]) + ("\n…" if n > 6 else "")
                messagebox.showwarning(
                    "缺少备份，注入已停止",
                    f"以下 {n} 个文件还没有备份：\n\n{preview}\n\n"
                    "为防止无法还原，请先点击 [1 一键备份] 生成备份，再进行注入。")
                self.logline("[阻止] 缺少备份，注入已停止：")
                for r in missing:
                    self.logline(f"        - {r}")
                return

        def worker():
            names = {"backup": "备份", "inject": "注入", "rollback": "回滚",
                     "verify": "校验"}
            totals = {}
            try:
                for m in MODULES:
                    r = {"backup": self.do_backup, "inject": self.do_inject,
                         "rollback": self.do_rollback, "verify": self.do_verify}[action](m, target)
                    if isinstance(r, dict):
                        for k, v in r.items():
                            totals[k] = totals.get(k, 0) + v
                # 右键菜单（HKCU 注册表）——与文件模块无关，附加在同一流程里
                mr = self.do_menu(action)
                if mr:
                    for k, v in mr.items():
                        totals[k] = totals.get(k, 0) + v
                if totals:
                    detail = "，".join(f"{k} {v}" for k, v in totals.items())
                    self.logline(f"\n===== 执行报告 [{names[action]}]："
                                 f"模块 {len(MODULES)}，{detail} =====")
            except Exception as e:
                self.logline(f"[异常] {action} 失败：{e}")
            finally:
                self.root.after(0, self.log_overview)

        threading.Thread(target=worker, daemon=True).start()

    # ---------- 右键菜单：备份/注入/回滚/校验 ----------
    def _menu_backup(self) -> Path:
        return app_dir() / "backup" / "_menu_registry.reg"

    def do_menu(self, action: str):
        bk = self._menu_backup()
        self.logline(f"\n===== [右键菜单] {action} =====")
        try:
            if action == "backup":
                if bk.exists():
                    self.logline(f"[跳过] 右键菜单已备份：{bk.name}")
                    return {"菜单跳过": 1}
                if menu_reg.backup(str(bk)):
                    self.logline(f"[成功] 右键菜单注册表已备份：{bk.name}")
                    return {"菜单备份": 1}
                self.logline("[失败] 右键菜单注册表备份失败")
                return {"菜单失败": 1}
            if action == "inject":
                if not bk.exists():
                    self.logline("[跳过] 无右键菜单备份，跳过菜单汉化（请先点 [1 一键备份]）")
                    return {"菜单跳过": 1}
                ok, msg = menu_reg.apply_zh()
                self.logline(f"[{'成功' if ok else '失败'}] {msg}")
                return {"菜单汉化": 1} if ok else {"菜单失败": 1}
            if action == "rollback":
                if not bk.exists():
                    self.logline("[跳过] 无右键菜单备份，跳过菜单还原")
                    return {"菜单跳过": 1}
                ok, msg = menu_reg.restore(str(bk))
                self.logline(f"[{'成功' if ok else '失败'}] {msg}")
                return {"菜单还原": 1} if ok else {"菜单失败": 1}
            if action == "verify":
                zh = menu_reg.is_zh()
                self.logline(f"[{'汉化' if zh else '原版'}] 右键菜单"
                             f"（{'已折叠为「AutoHotkey 脚本」子菜单' if zh else '未折叠，显示英文'}）")
                return {"菜单汉化": 1} if zh else {"菜单原版": 1}
        except Exception as e:
            self.logline(f"[异常] 右键菜单 {action} 失败：{e}")
            return {"菜单失败": 1}
        return {}

    def do_backup(self, m, target):
        self.logline(f"\n===== [{m.label}] 备份 =====")
        ok = skip = miss = 0
        for src_name, rel in self.items(m):
            s, d = target / rel, self._backup_map(m, rel)
            if not s.exists():
                self.logline(f"[缺失] {rel}"); miss += 1; continue
            if d.exists():
                self.logline(f"[跳过] 已备份 {rel}"); skip += 1; continue
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(s, d)
            self.logline(f"[成功] {rel}"); ok += 1
        self.logline(f"完成：备份 {ok}，跳过 {skip}，缺失 {miss}")
        return {"备份": ok, "跳过": skip, "缺失": miss}

    def do_inject(self, m, target):
        self.logline(f"\n===== [{m.label}] 注入 =====")
        nobk = [rel for _, rel in self.items(m) if not self._backup_map(m, rel).exists()]
        if nobk:
            self.logline("[阻止] 缺少备份，注入取消：")
            for r in nobk:
                self.logline(f"        - {r}")
            return {"注入": 0, "阻止": len(nobk)}
        ok = fail = 0
        for src_name, rel in self.items(m):
            s, d = self._src_in_res(m, src_name, rel), target / rel
            if not s.exists():
                self.logline(f"[缺失] 汉化源：{src_name}"); fail += 1; continue
            d.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.copy2(s, d)
                self.logline(f"[成功] {rel}"); ok += 1
            except Exception as e:
                self.logline(f"[失败] {rel}: {e}"); fail += 1
        self.logline(f"完成：注入 {ok}，失败 {fail}")
        return {"注入": ok, "失败": fail}

    def do_rollback(self, m, target):
        self.logline(f"\n===== [{m.label}] 回滚 =====")
        if not m.backup_dir.exists():
            self.logline(f"[失败] 没有备份目录：{m.backup_dir}")
            return {"还原": 0, "失败": len(self.items(m))}
        ok = fail = 0
        for src_name, rel in self.items(m):
            s, d = self._backup_map(m, rel), target / rel
            if not s.exists():
                self.logline(f"[缺失] 备份：{rel}"); fail += 1; continue
            try:
                d.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(s, d)
                self.logline(f"[成功] {rel}"); ok += 1
            except Exception as e:
                self.logline(f"[失败] {rel}: {e}"); fail += 1
        self.logline(f"完成：还原 {ok}，失败 {fail}")
        return {"还原": ok, "失败": fail}

    def do_verify(self, m, target):
        self.logline(f"\n===== [{m.label}] 校验 =====")
        cnt = {"原版": 0, "汉化": 0, "其他": 0, "缺失": 0}
        for src_name, rel in self.items(m):
            t, b, s = target / rel, self._backup_map(m, rel), self._src_in_res(m, src_name, rel)
            if not t.exists():
                self.logline(f"[缺失] 目标：{rel}"); cnt["缺失"] += 1; continue
            if not b.exists():
                self.logline(f"[警告] 无备份：{rel}"); cnt["缺失"] += 1; continue
            try:
                if sha256(t) == sha256(b):
                    state = "原版"
                elif s.exists() and sha256(t) == sha256(s):
                    state = "汉化"
                else:
                    state = "其他"
                cnt[state] += 1
                self.logline(f"[{state}] {rel}")
            except Exception as e:
                self.logline(f"[错误] {rel}: {e}"); cnt["其他"] += 1
        self.logline("汇总：原版 {原版}，汉化 {汉化}，其他 {其他}，缺失 {缺失}".format(**cnt))
        return cnt

    def log_overview(self):
        """在日志窗口输出概览：定位、提示、备份状态、汉化源状态、安装目录汉化状态。"""
        target = Path(self.target.get().strip())
        pairs = [(m, src, rel) for m in MODULES for src, rel in self.items(m)]
        n = len(pairs)
        nbk = sum(1 for m, src, rel in pairs if self._backup_map(m, rel).exists())
        nsrc = sum(1 for m, src, rel in pairs if self._src_in_res(m, src, rel).exists())
        cnt = {"原版": 0, "汉化": 0, "其他": 0, "缺失": 0}
        for m, src, rel in pairs:
            t = target / rel
            b, s = self._backup_map(m, rel), self._src_in_res(m, src, rel)
            if not t.exists():
                cnt["缺失"] += 1
                continue
            try:
                if b.exists() and sha256(t) == sha256(b):
                    cnt["原版"] += 1
                elif s.exists() and sha256(t) == sha256(s):
                    cnt["汉化"] += 1
                else:
                    cnt["其他"] += 1
            except OSError:
                cnt["其他"] += 1
        self.logline(f"[定位] 目标目录：{target}（命中 {_score_install(target)} 项）")
        self.logline("[提示] 注入前会检查备份；请先点 [1 一键备份] 生成备份")
        self.logline(f"[备份状态] 已备份 {nbk}/{n}，缺备份 {n - nbk}")
        self.logline(f"[汉化源状态] 已就绪 {nsrc}/{n}，缺失 {n - nsrc}")
        self.logline(f"[安装目录汉化状态] 原版 {cnt['原版']}，汉化 {cnt['汉化']}，"
                     f"其他 {cnt['其他']}，缺失 {cnt['缺失']}")
        _mzh = menu_reg.is_zh()
        self.logline(f"[右键菜单状态] {'已汉化并折叠' if _mzh else '未汉化（英文原版）'}"
                     f"（备份 {'有' if self._menu_backup().exists() else '无'}）")


def main():
    root = tk.Tk()
    try:
        root.call("tk", "scaling", 1.25)
    except Exception:
        pass
    _ico = res_base().parent / "app.ico"
    if _ico.exists():
        try:
            root.iconbitmap(str(_ico))
        except Exception:
            pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
