# Restart the Flask server: stop run_live.py, start it again.
$app = "C:\Users\user\Documents\MotherTalk-Review\mothertalk_app"
$py = "$app\venv\Scripts\python.exe"
$procs = Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*run_live.py*" }
foreach ($p in $procs) {
    try { Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop; Write-Output ("stopped run_live PID " + $p.ProcessId) } catch { Write-Output ("could not stop " + $p.ProcessId + ": " + $_.Exception.Message) }
}
Start-Sleep -Seconds 2
$proc = Start-Process -FilePath $py -ArgumentList "run_live.py" -WorkingDirectory $app -PassThru -WindowStyle Hidden
Write-Output ("started run_live.py PID " + $proc.Id)
Start-Sleep -Seconds 4
try {
    $r = Invoke-WebRequest -Uri http://127.0.0.1:5000/ -UseBasicParsing -TimeoutSec 10
    Write-Output ("site: " + $r.StatusCode)
} catch {
    Write-Output ("site not up yet: " + $_.Exception.Message)
}
