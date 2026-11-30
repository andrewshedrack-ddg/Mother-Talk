# Start the Flask server (run_live.py, port 5000) in the background,
# so it keeps running after this command returns.
$app = "C:\Users\user\Documents\MotherTalk-Review\mothertalk_app"
$py = "$app\venv\Scripts\python.exe"
$proc = Start-Process -FilePath $py -ArgumentList "run_live.py" -WorkingDirectory $app -PassThru -WindowStyle Hidden
Write-Output ("started run_live.py PID " + $proc.Id)
Start-Sleep -Seconds 4
try {
    $r = Invoke-WebRequest -Uri http://127.0.0.1:5000/ -UseBasicParsing -TimeoutSec 10
    Write-Output ("site: " + $r.StatusCode)
} catch {
    Write-Output ("site not up yet: " + $_.Exception.Message)
}
