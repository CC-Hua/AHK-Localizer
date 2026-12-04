; This file is part of a trick for allowing a v2 script to relaunch itself with
; v2 when the user attempts to execute it with v1.  See inc\bounce-v1.ahk.

#NoTrayIcon

if (A_ScriptFullPath = A_LineFile)
{
    MsgBox 16,, 此脚本不可直接执行。
    ExitApp 2
}

if (!A_Args.Length())
{
    Loop Files, %A_ScriptDir%\..\AutoHotkey32.exe, FR
    {
        Run "%A_LoopFileLongPath%" /force "%A_ScriptFullPath%"
        ExitApp
    }
}

MsgBox 16,, 此脚本需要 AutoHotkey v2，但当前由 v1 启动。
ExitApp 2