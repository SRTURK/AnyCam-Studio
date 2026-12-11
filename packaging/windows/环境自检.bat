@echo off
chcp 65001 >nul
setlocal
set "ROOT=%~dp0"
echo ========================================
echo   AnyCam Studio 1.4.0  环境自检
echo ========================================
echo.

if exist "%ROOT%_internal\python3??.dll" (
  echo [OK]   _internal 完整
) else (
  echo [缺失] _internal\python3??.dll
  echo        只拷了 exe！请把整个 AnyCam 文件夹一起复制。
  goto :tail
)

if exist "%ROOT%_internal\assets\fuji\x100vi_provia.bin" (echo [OK]   引擎资源 assets 完整) else (echo [缺失] assets 资源)

if exist "%ROOT%_internal\anycam.ico" (echo [OK]   图标资源) else (echo [警告] 缺少 anycam.ico)

set "ADOBE=%ANYCAM_ADOBE_DIR%"
if "%ADOBE%"=="" set "ADOBE=C:\ProgramData\Adobe\CameraRaw\CameraProfiles\Adobe Standard"
if exist "%ADOBE%" (
  for /f %%N in ('dir /b "%ADOBE%\*.dcp" 2^>nul ^| find /c /v ""') do echo [OK]   Adobe 配置目录: %ADOBE%  ^(%%N 个 .dcp^)
) else (
  echo [缺失] Adobe 配置目录: %ADOBE%
  echo        请安装 Adobe DNG Converter，或设置 ANYCAM_ADOBE_DIR
)

where nvidia-smi >nul 2>&1
if errorlevel 1 (
  echo [提示] 未检测到 NVIDIA 显卡：请把界面里的“设备”改成 cpu
) else (
  for /f "skip=1 tokens=*" %%G in ('nvidia-smi --query-gpu=name --format=csv,noheader 2^>nul') do echo [OK]   显卡: %%G
)

echo.
echo 缓存目录会落在 %%LOCALAPPDATA%%\AnyCam\cache，不可写时自动改用系统临时目录。
:tail
echo.
pause
