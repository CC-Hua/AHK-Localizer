@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ============================================================
echo  构建 AutoHotkey 汉化一体化工具
echo ============================================================

where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 未找到 python，请先安装 Python 3.10+ 并加入 PATH。
    pause
    exit /b 1
)

python -c "import PyInstaller" >nul 2>nul
if errorlevel 1 (
    echo [提示] 正在安装构建依赖 PyInstaller ...
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [错误] 依赖安装失败。
        pause
        exit /b 1
    )
)

echo [1/2] PyInstaller 打包 ...
python -m PyInstaller --onedir --noconsole --clean -y ^
    --name "AutoHotkey汉化工具" ^
    --icon app.ico ^
    --add-data "res;res" ^
    --add-data "app.ico;." ^
    app.py
if errorlevel 1 (
    echo [错误] 打包失败。
    pause
    exit /b 1
)

echo [2/3] 写入使用说明 ...
copy /Y "使用说明.txt" "dist\AutoHotkey汉化工具\使用说明.txt" >nul
if errorlevel 1 (
    echo [警告] 使用说明复制失败，请手动复制。
)

echo [3/3] 写入原版备份（若本地已有）...
if exist "backup\" (
    xcopy /E /I /Y /Q "backup" "dist\AutoHotkey汉化工具\backup" >nul
    if errorlevel 1 (
        echo [警告] 备份复制失败，程序内点 [1 备份] 也可生成。
    )
) else (
    echo [提示] 本地无 backup 目录，跳过；首次使用时请在程序内点 [1 备份]。
)

echo.
echo [完成] 产物目录：
echo   %~dp0dist\AutoHotkey汉化工具\
echo.
pause
