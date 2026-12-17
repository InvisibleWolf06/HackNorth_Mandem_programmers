# Creates Fieldbook shortcuts (Desktop + Start menu) that open the app with its own icon.
$here   = Split-Path -Parent $MyInvocation.MyCommand.Path
$pyw    = Join-Path $here ".venv\Scripts\pythonw.exe"
$icon   = Join-Path $here "assets\fieldbook.ico"
$shell  = New-Object -ComObject WScript.Shell
$desk   = [Environment]::GetFolderPath("Desktop")
$start  = Join-Path ([Environment]::GetFolderPath("Programs")) "Fieldbook"
New-Item -ItemType Directory -Force $start | Out-Null

function New-Link($path, $script, $desc) {
    $l = $shell.CreateShortcut($path)
    $l.TargetPath = $pyw
    $l.Arguments = '"' + (Join-Path $here $script) + '"'
    $l.WorkingDirectory = $here
    $l.IconLocation = "$icon,0"
    $l.Description = $desc
    $l.Save()
    Write-Output "Created $path"
}
New-Link (Join-Path $desk  "Fieldbook.lnk")      "launch_fieldbook.pyw" "Fieldbook - offline polar field librarian"
New-Link (Join-Path $start "Fieldbook.lnk")      "launch_fieldbook.pyw" "Fieldbook - offline polar field librarian"
New-Link (Join-Path $start "Stop Fieldbook.lnk") "stop_fieldbook.pyw"   "Stop the Fieldbook server"
