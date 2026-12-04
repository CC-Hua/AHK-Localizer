# Ahk2Exe 汉化源码（可复现构建）

本目录保留 `res\tray\patched\Compiler__Ahk2Exe.exe` 的完整汉化源码，
来自官方仓库 tag **`Ahk2Exe1.1.37.02a2c1`**，与本机安装的 1.1.37.02a2 版 exe 匹配。

`Ahk2Exe.ahk` 中的界面文本已翻译为中文（菜单、分组框、标签、按钮、状态栏、
标题、关于窗口），其余文件为原版依赖。

## 文件清单

```
ahk2exe-build/
├── Ahk2Exe.ahk            汉化后的主脚本
├── Compiler.ahk
├── Update.ahk
├── ScriptParser.ahk
├── Directives.ahk
├── IconChanger.ahk
├── BinMod.ahk
├── Ahk2Exe.ico
├── logo.png
└── Lib/
    ├── AHKType.ahk
    ├── VersionRes.ahk
    └── SetExeSubsystem.ahk
```

## 重新编译

需要 AutoHotkey **v1.1.37.02a2**（编译器 `Compiler\Ahk2Exe.exe` 与基础文件
`v1.1.37.02a2\AutoHotkeyU32.exe`）。在本目录执行：

```powershell
$fso = New-Object -ComObject Scripting.FileSystemObject
$base = $fso.GetFolder('C:\Program Files\AutoHotkey\v1.1.37.02a2').ShortPath
$compiler = $fso.GetFolder('C:\Program Files\AutoHotkey\Compiler').ShortPath + '\Ahk2Exe.exe'

& $compiler `
  /in  "$PWD\Ahk2Exe.ahk" `
  /out "$PWD\Ahk2Exe_zh.exe" `
  /base "$base\AutoHotkeyU32.exe" `
  /silent verbose
```

注意：

- `/in` 是输入 `.ahk`，`/out` 才是输出 exe。
- 路径含空格时必须用 8.3 短路径（`C:\PROGRA~1\...`），否则编译器会把路径截断。
- 重编译产物的数字签名会失效（不影响功能）。

## 为什么不用二进制补丁

`Ahk2Exe.exe` 是编译过的 AHK 脚本，运行时会解析内嵌脚本源码。对字符串池做
字节替换会破坏 AHK 语法（实测出现 `illegal in an expression` 错误），
因此采用"翻译源码 + 官方编译器重编译"的路线。

重编译产物还需再叠加托盘菜单的 UTF-16LE 字符串补丁，才是工具内置的
`Compiler__Ahk2Exe.exe`（界面 + 托盘超集汉化版）。


