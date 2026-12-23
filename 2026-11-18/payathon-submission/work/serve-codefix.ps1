$ErrorActionPreference = "Continue"
$py = "c:\Users\34622\Desktop\黑客松\CodeFix\.venv\Scripts\python.exe"
$main = "c:\Users\34622\Desktop\黑客松\CodeFix\backend\main.py"
$log = "c:\Users\34622\Desktop\黑客松\CodeFix\backend\data\server.log"
Set-Location "c:\Users\34622\Desktop\黑客松\CodeFix\backend"
while ($true) {
    & $py $main *>> $log
    Start-Sleep -Seconds 3
}
