; Run this script to launch or download and install Ahk2Exe into A_ScriptDir '\..\Compiler'.
#requires AutoHotkey v2.0

#include install.ahk
#include inc\GetGitHubReleaseAssetURL.ahk
#include inc\ZipExtract.ahk

#SingleInstance Force
InstallAhk2Exe

InstallAhk2Exe() {
    inst := Installation()
    inst.ResolveInstallDir()  ; This sets inst.InstallDir and inst.UserInstall
    
    finalPath := inst.InstallDir '\Compiler\Ahk2Exe.exe'
    if FileExist(finalPath) {
        ShellRun finalPath
        ExitApp
    }
    
    if !A_Args.Length {
        (inst.UserInstall) || SetTimer(() => (
            WinExist('ahk_class #32770 ahk_pid ' ProcessExist()) &&
            SendMessage(0x160C,, true, 'Button1') ; BCM_SETSHIELD := 0x160C
        ), -25)
        if MsgBox("Ahk2Exe 尚未安装，可以为您下载并安装。", "AutoHotkey", 'OkCancel') = 'Cancel'
            ExitApp
        if !A_IsAdmin && !inst.UserInstall {
            Run Format('*RunAs "{1}" /restart /script "{2}" /Y', A_AhkPath, A_ScriptFullPath)
            ExitApp
        }
    }
    
    tempDir := A_ScriptDir '\.staging' ; Avoid A_Temp for security reasons
    DirCreate tempDir
    SetWorkingDir tempDir
    deleteTempDir() {
        SetWorkingDir A_ScriptDir
        try FileDelete tempDir '\Ahk2Exe.zip'
        try DirDelete tempDir '\Compiler', true
        try DirDelete tempDir
    }
    abort(message) {
        deleteTempDir()
        MsgBox message,, "Iconx"
        ExitApp
    }
    
    TrayTip "正在下载 Ahk2Exe", "AutoHotkey"
    try
        Download GetGitHubReleaseAssetURL('AutoHotkey/Ahk2Exe'), 'Ahk2Exe.zip'
    catch as e
        abort "从 GitHub 下载最新 Ahk2Exe 发布版失败。`n`n错误：" e.Message
    
    TrayTip "正在安装 Ahk2Exe", "AutoHotkey"
    try
        ZipExtract 'Ahk2Exe.zip', 'Compiler'
    catch {
        MsgBox FileExist('Ahk2Exe.zip') ? "
        (
        自动安装 Ahk2Exe 需要满足以下任一条件：
            - 已启用 Windows 压缩文件夹支持。
            - 已安装并启用 PowerShell 5.0 或更高版本。
        
        两种方式均已尝试，但都失败了。
        )" : "Ahk2Exe.zip 在解压前丢失了。",, "Iconx"
    } else {
        inst.AddCompiler(tempDir '\Compiler')
        inst.Apply()        
    }
    
    deleteTempDir()
    
    if FileExist(finalPath)
        ShellRun finalPath
}
