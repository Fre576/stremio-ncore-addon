param([Parameter(Mandatory)][ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9_.@-]*$')][string]$Server)
$ErrorActionPreference = 'Stop'
$out = & ssh.exe -o StrictHostKeyChecking=yes -o BatchMode=yes -o ConnectTimeout=5 $Server 'cat ~/.local/state/stremio-soak-090/summary.json'
if ($LASTEXITCODE -ne 0) { throw 'Nem sikerult lekerdezni a szervert.' }
$out | ConvertFrom-Json | Format-List
