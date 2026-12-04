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
            "v2\\AutoHotkey32.exe", "v2\\AutoHotkey64_UIA.exe"]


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
]


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("AutoHotkey 汉化一体化工具")
        root.geometry("1120x740")  # 占位，稍后按内容自适应调整

        self.FONT = ("Microsoft YaHei UI", 11)
        self.FONT_BOLD = ("Microsoft YaHei UI", 11, "bold")
        self.FONT_TITLE = ("Microsoft YaHei UI", 16, "bold")
        style = ttk.Style(root)
        style.configure(".", font=self.FONT)
        style.configure("TButton", font=self.FONT, padding=5)
        style.configure("TLabel", font=self.FONT)
        style.configure("TEntry", font=self.FONT)
        style.configure("Treeview", font=self.FONT, rowheight=26)
        style.configure("Treeview.Heading", font=self.FONT_BOLD)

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
            if self.auto_locate(silent=True):
                self.logline("[提示] 注入前会检查备份；请先点 [1 备份] 生成备份")
                return
            self.logline("[定位] 自动扫描未找到，请手动选择目录")
            return
        self.logline(f"[定位] 默认目录有效：{self.target.get()}")
        self.logline("[提示] 注入前会检查备份；请先点 [1 备份] 生成备份")

    def _build_ui(self):
        # ---- 顶部：标题、目标目录 ----
        top = ttk.Frame(self.root, padding=(10, 8))
        top.pack(side="top", fill="x")
        ttk.Label(top, text="AutoHotkey 汉化一体化工具", font=self.FONT_TITLE).pack(anchor="w")
        ttk.Label(top, text="GUI 脚本汉化 + 托盘菜单汉化｜已合并为单一页面，一次操作同时处理全部文件",
                  foreground="#555").pack(anchor="w", pady=(2, 6))
        row = ttk.Frame(top)
        row.pack(fill="x")
        ttk.Label(row, text="目标目录：").pack(side="left")
        ttk.Entry(row, textvariable=self.target, width=64).pack(side="left", padx=(4, 6))
        ttk.Button(row, text="自动定位", command=self.auto_locate).pack(side="left")
        ttk.Button(row, text="选择目录…", command=self.choose_target).pack(side="left", padx=(6, 0))
        ttk.Label(top, text="提示：操作只写入上面选定的目录；建议先指向测试副本验证。",
                  foreground="#a00").pack(anchor="w", pady=(6, 0))

        # ---- 统一操作栏：一套按钮作用于两个模块 ----
        act = ttk.Frame(self.root, padding=(10, 6))
        act.pack(side="top", fill="x")
        for text, a in [("1 备份", "backup"), ("2 注入", "inject"), ("3 回滚", "rollback"),
                        ("4 校验", "verify"), ("5 状态", "status")]:
            ttk.Button(act, text=text, width=10,
                       command=lambda x=a: self.run_action(x)).pack(side="left", padx=(0, 8))
        ttk.Label(act, text="以上按钮同时作用于 GUI 脚本与托盘菜单的全部文件",
                  foreground="#060").pack(side="left", padx=(8, 0))

        # ---- 底部：日志，以及日志窗口正下方一行右对齐的「关于」 ----
        bottom = ttk.Frame(self.root, padding=(10, 0, 10, 8))
        bottom.pack(side="bottom", fill="x")
        ttk.Label(bottom, text="日志", font=self.FONT_BOLD).pack(anchor="w")
        logbox = ttk.Frame(bottom)
        logbox.pack(fill="x")
        self.log = tk.Text(logbox, height=7, wrap="none", font=("Consolas", 10))
        self.log.pack(fill="x", side="left", expand=True)
        sb = ttk.Scrollbar(logbox, command=self.log.yview)
        sb.pack(fill="y", side="right")
        self.log.configure(yscrollcommand=sb.set)
        ttk.Button(bottom, text="关于", width=8,
                   command=self.show_about).pack(anchor="e", pady=(6, 0))

        # ---- 中间：合并后的统一文件列表（14 个受控文件全部显示）----
        mid = ttk.Frame(self.root, padding=(10, 4))
        mid.pack(side="top", fill="both", expand=True)
        ttk.Label(mid, text="受控文件（两个模块合并显示）：", font=self.FONT_BOLD).pack(anchor="w", pady=(0, 4))
        cols = ("模块", "目标路径", "备份", "汉化源", "状态")
        self.tree = ttk.Treeview(mid, columns=cols, show="headings", height=14)
        widths = {"模块": 80, "目标路径": 430, "备份": 60, "汉化源": 70, "状态": 90}
        for c in cols:
            self.tree.heading(c, text=c)
            self.tree.column(c, width=widths[c], anchor="center" if c != "目标路径" else "w")
        self.tree.pack(fill="both", expand=True)
        ttk.Button(mid, text="刷新列表", command=self.refresh_all).pack(anchor="w", pady=(6, 0))
        self.refresh_all()

        # ---- 按内容自适应窗口大小 ----
        self.root.update_idletasks()
        need_w = self.root.winfo_reqwidth() + 16   # 左右留少量余量
        need_h = self.root.winfo_reqheight() + 8   # 上下留少量余量
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        w = min(max(need_w, 900), sw - 40)
        h = min(max(need_h, 560), sh - 80)
        self.root.geometry(f"{w}x{h}")
        self.root.minsize(min(w, 900), min(h, 560))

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
        ttk.Label(body, text="AutoHotkey 汉化一体化工具",
                  font=("Microsoft YaHei UI", 15, "bold")).pack(anchor="w")
        lines = [
            "",
            "功能说明",
            "· 单页操作：备份 / 注入 / 回滚 / 校验 / 状态一次处理全部 14 个文件",
            "· Compiler\\Ahk2Exe.exe 为界面 + 托盘超集汉化版",
            "  （基于官方 1.1.37.02a2 源码重编译）",
            "· 自动定位安装目录；注入前强制检查备份，保证可回滚",
            "· 仅修改所选目录内的受控文件；备份保存在程序目录 backup\\ 下",
            "",
            "适配版本",
            "· AutoHotkey v2.0.33（UX 启动器 / v2 主程序与 UIA / 32 位版 / 托盘菜单）",
            "· Compiler\\Ahk2Exe.exe 1.1.37.02a2（界面 + 托盘汉化）",
            "· 7 个 ui-* GUI 脚本与 Window Spy；其他小版本未经逐一验证",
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
            "· 如需恢复，请使用 [3 回滚] 从 backup\\ 目录还原原版文件。",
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
        self.refresh_all()
        return True

    def choose_target(self):
        d = filedialog.askdirectory(initialdir=self.target.get() or None, title="选择 AutoHotkey 安装目录")
        if d:
            self.target.set(os.path.normpath(d))
            self.logline(f"[目标] 已切换为：{self.target.get()}")
            self.refresh_all()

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

    def _src_in_res(self, m: Module, src_name: str) -> Path:
        if m.key == "gui":
            return m.res_dir / "localized" / "UX" / src_name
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
                    "为防止无法还原，请先点击 [1 备份] 生成备份，再进行注入。")
                self.logline("[阻止] 缺少备份，注入已停止：")
                for r in missing:
                    self.logline(f"        - {r}")
                return

        def worker():
            names = {"backup": "备份", "inject": "注入", "rollback": "回滚",
                     "verify": "校验", "status": "状态"}
            totals = {}
            try:
                for m in MODULES:
                    r = {"backup": self.do_backup, "inject": self.do_inject,
                         "rollback": self.do_rollback, "verify": self.do_verify,
                         "status": self.do_status}[action](m, target)
                    if isinstance(r, dict):
                        for k, v in r.items():
                            totals[k] = totals.get(k, 0) + v
                if totals:
                    detail = "，".join(f"{k} {v}" for k, v in totals.items())
                    self.logline(f"\n===== 执行报告 [{names[action]}]："
                                 f"模块 {len(MODULES)}，文件 {sum(totals.values())}，{detail} =====")
            except Exception as e:
                self.logline(f"[异常] {action} 失败：{e}")
            finally:
                self.root.after(0, self.refresh_all)

        threading.Thread(target=worker, daemon=True).start()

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
            s, d = self._src_in_res(m, src_name), target / rel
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
            t, b, s = target / rel, self._backup_map(m, rel), self._src_in_res(m, src_name)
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

    def do_status(self, m, target):
        self.logline(f"\n===== [{m.label}] 状态 =====")
        n = 0
        for src_name, rel in self.items(m):
            b = "是" if self._backup_map(m, rel).exists() else "否"
            l = "是" if self._src_in_res(m, src_name).exists() else "否"
            self.logline(f"{rel}    备份={b}    汉化源={l}")
            n += 1
        return {"文件": n}

    def refresh_all(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        target = Path(self.target.get().strip())
        for m in MODULES:
            for src_name, rel in self.items(m):
                b = "✓" if self._backup_map(m, rel).exists() else "—"
                l = "✓" if self._src_in_res(m, src_name).exists() else "—"
                state = "—"
                t = target / rel
                if t.exists() and self._backup_map(m, rel).exists():
                    try:
                        if sha256(t) == sha256(self._backup_map(m, rel)):
                            state = "原版"
                        elif sha256(t) == sha256(self._src_in_res(m, src_name)):
                            state = "汉化"
                        else:
                            state = "其他"
                    except Exception:
                        state = "读取失败"
                self.tree.insert("", "end", values=(m.label, rel, b, l, state))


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
