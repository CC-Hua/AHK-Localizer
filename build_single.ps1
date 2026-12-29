# 构建 AutoHotkey一键汉化工具 单文件零依赖版（C# WinForms / .NET Framework 4.8）
# 用法：powershell -ExecutionPolicy Bypass -File build_single.ps1
param(
    [string]$OutFile = ""
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
if (-not $OutFile) { $OutFile = Join-Path $root 'dist\AutoHotkey汉化工具-v2.0.35.exe' }

$res = Join-Path $root 'res'
$src = Join-Path $root 'src\Program.cs'
$manifest = Join-Path $root 'src\app.manifest'
$ico = Join-Path $root 'app.ico'
$outDir = Split-Path $OutFile -Parent
if (-not (Test-Path -LiteralPath $outDir)) { New-Item -ItemType Directory -Path $outDir | Out-Null }

# 1) 把 res\ 打包成内存资源 ZIP（使用正斜杠条目名）
$tmpZip = Join-Path $env:TEMP ("AHKResources_" + [Guid]::NewGuid().ToString('N') + ".zip")
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
$fs = [System.IO.File]::Create($tmpZip)
$zip = New-Object System.IO.Compression.ZipArchive($fs, [System.IO.Compression.ZipArchiveMode]::Create)
try {
    Get-ChildItem -LiteralPath $res -Recurse -File | Sort-Object FullName | ForEach-Object {
        $rel = $_.FullName.Substring($res.Length + 1).Replace('\', '/')
        $entry = $zip.CreateEntry($rel, [System.IO.Compression.CompressionLevel]::Optimal)
        $es = $entry.Open()
        $bytes = [System.IO.File]::ReadAllBytes($_.FullName)
        $es.Write($bytes, 0, $bytes.Length)
        $es.Dispose()
    }
} finally {
    $zip.Dispose()
    $fs.Dispose()
}

# 2) 调用系统自带 .NET Framework C# 编译器（csc.exe）
$winDir = $env:SystemRoot
if (-not $winDir) { $winDir = 'C:\Windows' }
$csc = Join-Path $winDir 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path -LiteralPath $csc)) {
    $csc = Join-Path $winDir 'Microsoft.NET\Framework\v4.0.30319\csc.exe'
}
if (-not (Test-Path -LiteralPath $csc)) { throw "未找到 .NET Framework 4.x 编译器 csc.exe" }
$fw = Split-Path $csc -Parent

$args = @(
    '/nologo',
    '/target:winexe',
    '/platform:anycpu',
    '/optimize+',
    '/codepage:65001',
    "/win32icon:$ico",
    "/win32manifest:$manifest",
    "/resource:$tmpZip,AHKResources.zip",
    "/out:$OutFile",
    "/r:$fw\System.dll",
    "/r:$fw\System.Core.dll",
    "/r:$fw\System.Drawing.dll",
    "/r:$fw\System.Windows.Forms.dll",
    "/r:$fw\System.IO.Compression.dll",
    "/r:$fw\System.IO.Compression.FileSystem.dll",
    $src
)
try {
    & $csc @args
    if ($LASTEXITCODE -ne 0) { throw "csc 编译失败，退出码 $LASTEXITCODE" }
} finally {
    Remove-Item -LiteralPath $tmpZip -Force -ErrorAction SilentlyContinue
}

$exe = Get-Item -LiteralPath $OutFile
Write-Host ("构建成功: {0} ({1:N0} 字节, {2:N2} MB)" -f $exe.FullName, $exe.Length, ($exe.Length / 1MB))
