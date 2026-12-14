@echo off
rem 绿色启动：不装服务、不写注册表、不要管理员权限
setlocal
set DIR=%~dp0

rem 如果同目录下有 jre\ ，就用它；否则用系统 PATH 里的 java
if exist "%DIR%jre\bin\java.exe" (
    set JAVA="%DIR%jre\bin\java.exe"
) else (
    set JAVA=java
)

%JAVA% -Dfile.encoding=UTF-8 -jar "%DIR%mailbridge.jar" "%DIR%config.properties"
pause
