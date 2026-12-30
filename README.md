# AutoHotkey一键汉化工具

Windows 桌面应用：把 AutoHotkey 安装目录里的 **GUI 界面脚本**、**托盘菜单**、**帮助文档（CHM）** 和 **资源管理器右键菜单** 一次性汉化为中文。

三个文件模块合并为单一页面、一套操作，一次备份 / 注入 / 回滚 / 校验同时处理全部 32 个受控文件，外加右键菜单汉化折叠。

**单文件零依赖**：程序为单个 `AutoHotkey汉化工具-v2.0.36.exe`（C# WinForms / .NET Framework 4.8，Windows 11 系统自带），
汉化资源全部内嵌在 exe 中，不需要 `_internal\`、Python 或任何 DLL；运行时只在 exe 同目录生成 `backup\` 备份目录。

## 功能特性

- **单文件零依赖**：单个 exe 即可运行，无外部目录/临时释放文件，启动快
- **自动提权**：启动时通过应用清单自动请求管理员权限（UAC），确保能写入 AutoHotkey 安装目录
- **单页统一操作**：备份、注入、回滚、校验，一次作用于三个文件模块 + 右键菜单
- **结果高亮**：日志末尾高亮显示「汉化成功 / 汉化未成功」及数量统计，每次执行报告单独高亮
- **右键菜单汉化折叠**：`.ahk` 右键菜单「运行脚本」「以管理员身份运行」置顶，
  其余汉化并折叠为「AutoHotkey 脚本」子菜单（使用 UI 访问权限运行 / 编辑脚本 / 编译脚本 / 编译脚本（GUI））；
  保留图标、非粗体；写入 `HKCU\Software\Classes`（免管理员权限），随备份保存、可回滚
- **中文帮助文档**：v1/v2 的 `AutoHotkey.chm` 替换为官方社区（wyagd001）简体中文版，随备份/回滚管理
- **32 个受控文件**：17 个汉化脚本（7 个 ui-* GUI + 10 个安装/启动/关联脚本）+ 13 个 exe 托盘菜单
  （UX/v2 主程序、32 位版、三个 UIA 版、v1.1.37.02 六个 exe、Ahk2Exe）+ 2 个中文 CHM 帮助文档
- **Ahk2Exe 超集汉化**：`Compiler\Ahk2Exe.exe` 同时汉化编译器 GUI 界面与托盘右键菜单
  （基于官方 `Ahk2Exe1.1.37.02a2` 源码重编译，非字符串池硬补丁）
- **自动定位安装目录**：注册表（`HKLM/HKCU\SOFTWARE\AutoHotkey\InstallDir`）+ Program Files 扫描，
  按 7 个受控 exe 命中数打分选最佳匹配
- **备份保护**：注入前强制检查备份，任一文件缺备份即弹窗阻止，杜绝无法回滚
- **执行报告**：每次操作在日志末尾输出一行跨模块统计汇总
- **关于窗口**：功能说明、适配版本、免责声明

## 适配版本

- AutoHotkey **v2.0.36**（UX 启动器 / v2 主程序与 UIA / 32 位版 / 托盘菜单）
- `Compiler\Ahk2Exe.exe` **1.1.37.02a2**（界面 + 托盘汉化）
- AutoHotkey **v1.1.37.02**（U64 / U32 / A32 及其 UIA 版托盘菜单）
- 17 个汉化脚本（7 个 GUI + 10 个安装/启动/关联）；其他小版本未经逐一验证
- 工具版本号与适配的 AutoHotkey 版本保持一致：**v2.0.36**
- 帮助文档：v1 中文 CHM = **1.1.37.02**（与本机同版本）；v2 中文 CHM = **2.0.19**（社区翻译版，略滞后于 v2.0.36）

## 目录结构

```
AHK_Localizer_App/
├── src/Program.cs         主程序（C# WinForms，.NET Framework 4.8）
├── build_single.ps1       构建脚本（打包内嵌资源 ZIP + 调用系统 csc.exe）
├── build.bat              Windows 一键构建入口
├── app.ico                应用图标（AHK 图标 + "汉"角标）
├── 使用说明.txt           随发布包分发的用户说明
├── README.md
├── LICENSE / NOTICE.md
├── res/
│   ├── gui/
│   │   ├── manifest.txt                 17 个脚本的相对路径清单
│   │   └── localized/UX/*.ahk           汉化后的 GUI 脚本
│   ├── tray/
│   │   ├── manifest.txt                 13 个 exe 的 "资源名|目标相对路径" 映射
│   │   └── patched/*.exe                托盘菜单汉化后的 exe
│   └── help/
│       ├── manifest.txt                 2 个 CHM 的 "资源名|目标相对路径" 映射
│       └── localized/*.chm              官方社区简体中文帮助文档
├── tools/                 汉化资源生成工具（ahk2exe-build / tray-patch 等）
├── app.py / menu_reg.py  旧版 Python 实现（保留备查，不参与当前构建）
└── AutoHotkey汉化工具.spec / requirements.txt  旧版 PyInstaller 配置（备查）
```

`backup/`（原版备份）与 `dist/`（构建产物）为运行时/构建生成目录，不纳入源码仓库；发布压缩包也不包含 `backup\`：
首次使用时在本程序里点 **[1 一键备份]** 即可从目标安装目录生成原版备份。
备份固定保存在 exe 同目录的 `backup\` 下。

## 快速开始

### 方式一：使用本地打包

解压 `AHK-Localizer-v2.0.36.zip`，双击其中的 `AutoHotkey汉化工具-v2.0.36.exe` 即可运行（单文件，无需其他目录）；
首次运行请先点 **[1 一键备份]**。

### 方式二：从源码构建

环境要求：Windows + .NET Framework 4.x（系统自带 `csc.exe`），无需安装 Python 或 Visual Studio。

```bat
build.bat
```

或直接：

```powershell
powershell -ExecutionPolicy Bypass -File build_single.ps1
```

产物为单个文件 `dist\AutoHotkey汉化工具-v2.0.36.exe`（约 11.6 MB），`res\` 会打包为 ZIP 内嵌进 exe。

## 使用流程

1. 启动程序，自动定位安装目录（或手动 **[选择目录…]**）
2. 点 **[1 一键备份]** 生成原版备份（已备份的文件自动跳过，含右键菜单注册表）
3. 点 **[2 一键注入]** 一次完成 32 个文件汉化（含 2 个中文 CHM）+ 右键菜单汉化折叠
4. 点 **[4 一键校验]** 确认；需要还原时点 **[3 一键回滚]**（含右键菜单还原）

日志末尾每次操作都会输出一行执行报告汇总，例如：

```
===== 执行报告 [校验]：模块 3，原版 0，汉化 32，其他 0，缺失 0，菜单汉化 1 =====
```

## 技术实现说明

- 主程序为 C# WinForms（.NET Framework 4.8，系统自带），由 `build_single.ps1` 调用系统
  `csc.exe` 编译为单个 `winexe`；`res\` 目录打包为 `AHKResources.zip` 作为 exe 资源内嵌，
  运行时用 `ZipArchive` 直接从资源流读取，不释放临时文件。
- 右键菜单与备份/回滚直接调用 `Microsoft.Win32.Registry` API，不再启动 `reg.exe`，
  不会出现黑框闪烁；`backup\_menu_registry.reg` 仍会生成一份删除型撤销脚本作兼容记录。
- `Ahk2Exe.exe` 是编译过的 AHK 脚本，运行时会解析内嵌脚本源码。对它的 GUI 汉化
  采用**官方源码翻译 + 重新编译**路线；直接做字符串池字节补丁会破坏脚本语法。
  可复现的汉化源码见 `tools/ahk2exe-build/`。
- 其余 12 个 exe 为 UTF-16LE 菜单字符串的原地替换，文件大小不变：
  `.rdata` 静态菜单表槽位不足补 `0x00`；`.rsrc` 的菜单/对话框模板槽位不足补空格 `0x20`，保持资源结构有效。
  v2/UX 的补丁脚本见 `tools/tray-patch/patch_tray.py`（2.0.36 全部 6 个受控 exe 可一键重生成）。
- 安装器升级时如保留旧版本目录（如 `v2.0.33\`）不纳入受控清单；`v2\AutoHotkey.exe` 是指向
  `v2\AutoHotkey64.exe` 的符号链接，两者补丁内容一致，备份/注入/回滚按内容读写、链接本身保持不变。
- GUI 脚本中用作按钮名、配置值、菜单触发词的英文保留，以维持功能逻辑。
- 帮助文档 CHM 为整文件替换：采用 AutoHotkey 官方社区（wyagd001）翻译的简体中文版，
  v1 版与本机同为 1.1.37.02，v2 版为 2.0.19（社区维护，可能略滞后）。属第三方翻译，
  内容以英文原版为准；原版 CHM 纳入 backup，可随时回滚。

## 免责声明

本工具为非官方第三方辅助程序，与 AutoHotkey 官方无关。汉化会修改目标目录内的
原版文件并使 exe 数字签名失效，可能触发安全软件提示或影响自动更新，风险请自行评估。
因使用本工具造成的任何数据丢失或软件异常，由使用者自行承担。