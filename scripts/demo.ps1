# One-command demo for Windows PowerShell (same as scripts/demo.sh). Owner: Custodian.
#   .\scripts\demo.ps1                 reset the database, ingest the 7 days, open the dashboard
#   .\scripts\demo.ps1 -NoDashboard    same, without launching Streamlit
# If scripts are blocked: powershell -ExecutionPolicy Bypass -File scripts\demo.ps1
param([switch]$NoDashboard)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

# Use the project virtualenv if there is one (.venv or venv).
$py = $null
foreach ($candidate in @(".venv\Scripts\python.exe", "venv\Scripts\python.exe")) {
    if (Test-Path $candidate) { $py = $candidate; break }
}
if (-not $py) { $py = "python" }
Write-Host "Python: $py"

& $py scripts\run_7_days.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if ($NoDashboard) { exit 0 }
if (Test-Path app\dashboard.py) {
    Write-Host "Opening the dashboard on http://localhost:8501 (Ctrl+C to stop)"
    & $py -m streamlit run app\dashboard.py
} else {
    Write-Host "app/dashboard.py not delivered yet (Quality & Privacy): dashboard skipped."
}
