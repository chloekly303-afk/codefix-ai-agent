Set-Location "c:\Users\34622\Desktop\黑客松\CodeFix"
$proc = Start-Process -FilePath "node" -ArgumentList "tunnel.js" -NoNewWindow -PassThru -RedirectStandardOutput "tunnel_out.txt" -RedirectStandardError "tunnel_err.txt"
Start-Sleep -Seconds 10
Get-Content "tunnel_out.txt"
Get-Content "tunnel_err.txt" -ErrorAction SilentlyContinue
