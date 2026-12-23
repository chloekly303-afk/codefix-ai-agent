@echo off
cd /d "c:\Users\34622\Desktop\黑客松\CodeFix\backend"
set HOST=0.0.0.0
set PORT=8000
"c:\Users\34622\Desktop\黑客松\CodeFix\.venv\Scripts\python.exe" main.py >> "c:\Users\34622\Desktop\黑客松\CodeFix\backend\server.out.log" 2>> "c:\Users\34622\Desktop\黑客松\CodeFix\backend\server.err.log"
