; This script clears any file type assocation made via the "open with" dialog,
; so that the standard registration under HKCR\.ahk can take effect.
#include inc\bounce-v1.ahk
/* v1 stops here */
#requires AutoHotkey v2.0

keyname := "HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.ahk\UserChoice"
initial_progid := RegRead(keyname, "ProgId", "")
legacy_key := "HKCU\Software\Classes\.ahk"
legacy_assoc := RegRead(legacy_key,, "AutoHotkeyScript")
if A_Args.Length && A_Args[1] = '/check' {
    if (initial_progid = "" || initial_progid = "AutoHotkeyScript") && legacy_assoc = "AutoHotkeyScript"
        || MsgBox("看来您使用了不受支持的方式来设置 .ahk 文件的默认程序。"
            . "这将导致标准右键菜单和启动器（版本自动检测）功能"
            . "无法正常工作。是否要为您重置此设置？", "AutoHotkey", "Icon! y/n") != "yes"
        ExitApp
}
reg_file_path := A_Temp "\reset-ahk-file-association.reg"
FileOpen(reg_file_path, "w").Write("Windows Registry Editor Version 5.00`n"
    . "[-" keyname "]`n")
EnvSet "__COMPAT_LAYER", "RunAsInvoker"
RunWait 'regedit.exe /S "' reg_file_path '"'
EnvSet "__COMPAT_LAYER", ""
if legacy_assoc != "AutoHotkeyScript"
    RegWrite "AutoHotkeyScript", "REG_SZ", legacy_key
DllCall("shell32\SHChangeNotify", "uint", 0x08000000, "uint", 0, "int", 0, "int", 0) ; SHCNE_ASSOCCHANGED
FileDelete reg_file_path
new_progid := RegRead(keyname, "ProgId", "")
if (new_progid != "" || A_LastError != 2)
    MsgBox "出错了，重置可能"
        . "didn't work.`n`nCurrent association: "
        . (new_progid = "" ? "(unknown)" : new_progid), "AutoHotkey", "Icon!"
else if (initial_progid != "" || legacy_assoc != "AutoHotkeyScript")
    MsgBox "当前用户的 .ahk 文件关联已重置。", "AutoHotkey", "Iconi"
else
    MsgBox "看来当前用户的设置"
        . "未覆盖默认的 .ahk 文件选项。虽然已尝试重置，"
        . "attempted anyway, but it probably had no effect.", "AutoHotkey", "Icon!"