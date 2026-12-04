# AutoHotkey 汉化一体化工具

Windows 桌面应用：把 AutoHotkey 安装目录里的 **GUI 界面脚本** 和 **托盘菜单** 一次性汉化为中文。

两个模块合并为单一页面、一套操作，一次备份 / 注入 / 回滚 / 校验 / 状态同时处理全部 14 个受控文件。

## 功能特性

- **单页统一操作**：备份、注入、回滚、校验、状态，一次作用于两个模块
- **14 个受控文件**：7 个 GUI 脚本（`UX\ui-*.ahk`、`WindowSpy.ahk`）+ 7 个 exe 托盘菜单
  （UX/v2 主程序、32 位版、两个 UIA 版、Ahk2Exe）
- **Ahk2Exe 超集汉化**：`Compiler\Ahk2Exe.exe` 同时汉化编译器 GUI 界面与托盘右键菜单
  （基于官方 `Ahk2Exe1.1.37.02a2` 源码重编译，非字符串池硬补丁）
- **自动定位安装目录**：注册表（`HKLM/HKCU\SOFTWARE\AutoHotkey\InstallDir`）+ Program Files 扫描，
  按 5 个受控 exe 命中数打分选最佳匹配
- **备份保护**：注入前强制检查备份，任一文件缺备份即弹窗阻止，杜绝无法回滚
- **执行报告**：每次操作在日志末尾输出一行跨模块统计汇总
- **关于窗口**：功能说明、适配版本、免责声明

## 适配版本

- AutoHotkey **v2.0.33**（UX 启动器 / v2 主程序与 UIA / 32 位版 / 托盘菜单）
- `Compiler\Ahk2Exe.exe` **1.1.37.02a2**（界面 + 托盘汉化）
- 7 个 ui-* GUI 脚本与 Window Spy；其他小版本若目录结构相同亦可使用，未经逐一验证

## 目录结构

```
AHK_Localizer_App/
├── app.py                 主程序（tkinter，仅标准库）
├── app.ico                应用图标（AHK 图标 + "汉"角标）
├── requirements.txt       构建依赖（PyInstaller）
├── build.bat              Windows 一键构建脚本
├── 使用说明.txt           随发布包分发的用户说明
├── README.md
├── LICENSE
├── .gitignore
└── res/
    ├── gui/
    │   ├── manifest.txt                 7 个 GUI 脚本的相对路径清单
    │   └── localized/UX/*.ahk           汉化后的 GUI 脚本
    └── tray/
        ├── manifest.txt                 4 个 exe 的 "资源名|目标相对路径" 映射
        └── patched/*.exe                托盘菜单汉化后的 exe
```

`backup/`（原版备份）与 `dist/`（构建产物）为运行时/构建生成目录，不纳入源码仓库：
首次使用时在本程序里点 **[1 备份]** 即可从目标安装目录生成原版备份。

## 快速开始

### 方式一：直接下载发布包

下载 Releases 中的 `AHK-Localizer-v1.0.1.zip`，解压后双击 `AutoHotkey汉化工具.exe`。

### 方式二：从源码运行

需要 Python 3.10+（Windows，含 tkinter）：

```powershell
pip install -r requirements.txt
python app.py
```

### 方式三：自行构建独立 exe

```bat
build.bat
```

产物在 `dist\AutoHotkey汉化工具\`，内含 `AutoHotkey汉化工具.exe`、`_internal\`、
`使用说明.txt`。构建脚本会自动把使用说明复制进产物目录（PyInstaller `--clean`
会清空该目录，故每次构建后都要重新复制）。

## 使用流程

1. 启动程序，自动定位安装目录（或手动 **[选择目录…]**）
2. 点 **[1 备份]** 生成原版备份（已备份的文件自动跳过）
3. 点 **[2 注入]** 一次完成 14 个文件的汉化
4. 点 **[4 校验]** 确认；需要还原时点 **[3 回滚]**

日志末尾每次操作都会输出一行执行报告汇总，例如：

```
===== 执行报告 [校验]：模块 2，文件 14，原版 0，汉化 14，其他 0，缺失 0 =====
```

## 技术实现说明

- `Ahk2Exe.exe` 是编译过的 AHK 脚本，运行时会解析内嵌脚本源码。对它的 GUI 汉化
  采用**官方源码翻译 + 重新编译**路线；直接做字符串池字节补丁会破坏脚本语法。
  可复现的汉化源码见 `tools/ahk2exe-build/`。
- 其余 6 个 exe 为 UTF-16LE 菜单字符串的原地替换（字节数不超过原串，不足补 `0x00`），
  文件大小不变。
- GUI 脚本中用作按钮名、配置值、菜单触发词的英文保留，以维持功能逻辑。

## 免责声明

本工具为非官方第三方辅助程序，与 AutoHotkey 官方无关。汉化会修改目标目录内的
原版文件并使 exe 数字签名失效，可能触发安全软件提示或影响自动更新，风险请自行评估。
因使用本工具造成的任何数据丢失或软件异常，由使用者自行承担。
