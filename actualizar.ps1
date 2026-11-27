# Actualiza las ofertas, regenera la página y la publica en GitHub Pages.
# Pensado para correr cada 6 horas desde el Programador de tareas de Windows.
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$tools = Join-Path $root 'herramientas'
$log = Join-Path $root 'actualizar.log'
Start-Transcript -Path $log -Force | Out-Null
try {
    Set-Location $tools

    # Antivirus puede borrar archivos de playwright-core: se reinstala en cada corrida.
    if (Test-Path node_modules) { Remove-Item node_modules -Recurse -Force }
    npm install playwright-core --no-audit --no-fund 2>&1 | Out-Null

    # Respaldo de los datos actuales por si la extracción falla.
    foreach ($f in 'amazon.json', 'falabella.json') { if (Test-Path $f) { Copy-Item $f "$f.bak" -Force } }

    try { $env:TRM = (Invoke-RestMethod 'https://open.er-api.com/v6/latest/USD').rates.COP } catch { $env:TRM = '3600' }

    node amazon.js
    node envios-amazon.js
    node falabella.js

    $a = (Get-Content amazon.json -Raw | ConvertFrom-Json).Count
    $f = (Get-Content falabella.json -Raw | ConvertFrom-Json).Count
    Write-Output "Amazon: $a  Falabella: $f"
    if ($a -lt 10 -or $f -lt 3) {
        foreach ($n in 'amazon.json', 'falabella.json') { if (Test-Path "$n.bak") { Copy-Item "$n.bak" $n -Force } }
        throw "Extracción incompleta, se conservan los datos anteriores y no se publica."
    }

    node gen.js

    Set-Location $root
    git add docs herramientas actualizar.ps1 .gitignore
    git diff --cached --quiet
    if ($LASTEXITCODE -ne 0) {
        git commit -m ("Actualización de ofertas " + (Get-Date -Format 'yyyy-MM-dd HH:mm'))
        git push origin main
    } else {
        Write-Output "Sin cambios."
    }
} catch {
    Write-Output "ERROR: $_"
    exit 1
} finally {
    Stop-Transcript | Out-Null
}
