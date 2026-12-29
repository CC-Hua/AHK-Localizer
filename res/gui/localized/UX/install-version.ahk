; Run this script to download and install an additional AutoHotkey version.
; Specify the version as a single command line parameter.  If omitted or
; incomplete like "1.1" or "2.0", the latest version will be downloaded.
#requires AutoHotkey v2.0

#include install.ahk
#include inc\ZipExtract.ahk

A_ScriptName := "AutoHotkey"

InstallAutoHotkey A_Args.Length ? A_Args[1] : '1.1'

InstallAutoHotkey(version) {
    abort(message, extra?) {
        if IsSet(extra)
            message .= "`n`n具体信息：" SubStr(extra, 1, 100)
        MsgBox message,, "Iconx"
        ExitApp 1
    }
    
    ; Determine base version, for download directory
    baseVersion := RegExReplace(version, '^\d+(?:\.\d+)?\b\K.*')
    if IsInteger(baseVersion)
        baseVersion .= baseVersion = '1' ? '.1' : '.0'
    else if !IsNumber(baseVersion)
        abort "无效的版本。", version

    ; If version number is not exact, try to determine the latest compatible version
    if IsNumber(version) {
        url := Format('https://www.autohotkey.com/download/{}/version.txt', baseVersion)
        req := ComObject('Msxml2.XMLHTTP')
        req.open('GET', url, false)
        req.send()
        if req.status != 200
            throw Error(req.status ' - ' req.statusText, -1)
        currentVersion := req.responseText
        if !(currentVersion ~= '^\Q' baseVersion '\E\b')
            abort "识别最新可用版本时出错：下载的 version.txt 无效。", currentVersion
        version := currentVersion
    }

    ; Only versions for which a zip is available are supported by this script.
    ; 1.1.00.00 - 1.1.22.06 have no downloads available at the time of writing.
    ; 1.1.22.07 - 1.1.24.01 have one zip per exe.
    if VerCompare(version, '1.1') >= 0 && VerCompare(version, '1.1.24.02') < 0
        abort "此版本无法自动安装。", version

    inst := Installation()
    inst.ResolveInstallDir()

    if A_Args.Length < 2 && !A_IsAdmin && !inst.UserInstall {
        ExitApp RunWait(Format('*RunAs "{1}" /force /script "{2}" {3} /Y', A_AhkPath, A_ScriptFullPath, version))
    }

    zipName := VerCompare(version, '1.1.24.02') < 0
        ? 'AutoHotkey' StrReplace(version, '.') '.zip'
        : 'AutoHotkey_' version '.zip'
    url := Format('https://www.autohotkey.com/download/{}/{}', baseVersion, zipName)

    try {
        tempDir := inst.InstallDir '\.staging' ; Avoid A_Temp for security reasons
        try {
            DirCreate tempDir
            SetWorkingDir tempDir
        }
        catch OSError as e
            abort "准备临时目录时出错。", e.Message

        TrayTip "正在下载 AutoHotkey v" version, "AutoHotkey"
        try
            Download url, tempDir '\' zipName
        catch
            abort "下载失败。`n`nURL：" url

        TrayTip "正在安装 AutoHotkey v" version, "AutoHotkey"
        inst.SourceDir := tempDir '\v' version
        try
            ZipExtract tempDir '\' zipName, inst.SourceDir
        catch {
            abort FileExist(tempDir '\' zipName) ? "
            (
            自动安装其他 AutoHotkey 版本需要满足以下任一条件：
                - 已启用 Windows 压缩文件夹支持。
                - 已安装并启用 PowerShell 5.0 或更高版本。
            
            两种方式均已尝试，但都失败了。
            )" : zipName " 在解压前丢失了。"
        } finally
        try
            FileDelete zipName
        catch
            MsgBox '无法删除临时文件 "' tempDir '\' zipName '".',, "Icon!"'
        
        try localUX := inst.Hashes['UX\install.ahk']
        catch
            localUX := {Version: ''}
        try {
            if VerCompare(localUX.Version, version) < 0
                && FileExist(inst.SourceDir '\UX\install.ahk')
                && FileExist(inst.SourceDir '\AutoHotkey32.exe') {
                ; Launch install, exit to avoid conflict, use cmd to delete tempDir
                Run Format('"{3}" /c ""{1}\AutoHotkey32.exe" "{1}\UX\install.ahk" /to "{2}" & '
                    . 'rmdir /s /q "{4}\v{5}" & rmdir "{4}""'
                    , inst.SourceDir, inst.InstallDir, A_ComSpec, tempDir, version), inst.InstallDir, "Hide"
                ExitApp
            }
            else
                inst.InstallExtraVersion
        }
        catch as e
            abort "安装过程中出错。", e.Message
    }
    finally {
        try DirDelete tempDir '\v' version, true
        try DirDelete tempDir
    }

    TrayTip
    MsgBox "AutoHotkey v" version " 现已安装。"
}
