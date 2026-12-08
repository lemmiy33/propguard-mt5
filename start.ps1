$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Starting PropGuard MT5 Backend (http://127.0.0.1:8000)..." -ForegroundColor Cyan
$backend = Start-Process -FilePath "$root\backend\.venv\Scripts\python.exe" `
  -ArgumentList "-m uvicorn main:app --host 127.0.0.1 --port 8000" `
  -WorkingDirectory "$root\backend" `
  -PassThru

Write-Host "Starting PropGuard MT5 Frontend (http://localhost:5173)..." -ForegroundColor Green
$frontend = Start-Process -FilePath "npm.cmd" `
  -ArgumentList "run dev" `
  -WorkingDirectory "$root\frontend" `
  -PassThru

Write-Host ""
Write-Host "PropGuard MT5 is running! Open http://localhost:5173 in your browser." -ForegroundColor Yellow
Write-Host "Press Ctrl+C or close this window to stop both servers." -ForegroundColor Gray

try {
  Wait-Process -Id $backend.Id, $frontend.Id
} finally {
  if (!$backend.HasExited) { Stop-Process -Id $backend.Id -Force }
  if (!$frontend.HasExited) { Stop-Process -Id $frontend.Id -Force }
}
