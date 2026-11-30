# Actualiza las ofertas, regenera la página y la publica en GitHub Pages.
# Corre cada 6 horas desde el Programador de tareas de Windows (tarea "OfertasBlackFriday").
# Usa Python + Microsoft Edge (sin Node.js).
$ErrorActionPreference = 'Continue'
$root = $PSScriptRoot
$tools = Join-Path $root 'herramientas'
$log = Join-Path $root 'actualizar.log'
$env:PYTHONIOENCODING = 'utf-8'
Start-Transcript -Path $log -Force | Out-Null
try {
    Set-Location $tools
    try {
        $trm = [double](Invoke-RestMethod 'https://open.er-api.com/v6/latest/USD').rates.COP
        $env:TRM = $trm.ToString([Globalization.CultureInfo]::InvariantCulture)
    } catch { $env:TRM = '3600' }

    # Mínimo de ofertas para aceptar la extracción de cada tienda; si queda por debajo, se conservan los datos anteriores.
    $minimos = @{ 'amazon' = 20; 'falabella' = 20; 'alkosto' = 10; 'ktronix' = 10; 'homecenter' = 1 }
    foreach ($t in $minimos.Keys) { if (Test-Path "$t.json") { Copy-Item "$t.json" "$t.json.bak" -Force } }

    python -u amazon.py
    python -u falabella.py
    python -u alkosto.py

    foreach ($t in $minimos.Keys) {
        $n = 0
        try { $n = @(Get-Content "$t.json" -Raw -Encoding UTF8 | ConvertFrom-Json).Count } catch {}
        Write-Output "$t : $n ofertas"
        if ($n -lt $minimos[$t] -and (Test-Path "$t.json.bak")) {
            Write-Output "  -> extracción incompleta, se conservan los datos anteriores"
            Copy-Item "$t.json.bak" "$t.json" -Force
        }
        Remove-Item "$t.json.bak" -ErrorAction SilentlyContinue
    }

    python gen.py
    if ($LASTEXITCODE -ne 0) { throw "Falló la generación de la página" }

    Set-Location $root
    git pull -q --rebase origin main
    git add docs historial herramientas/*.json herramientas/*.py actualizar.ps1 .gitignore
    git diff --cached --quiet
    if ($LASTEXITCODE -ne 0) {
        git commit -q -m ("Actualización de ofertas " + (Get-Date -Format 'yyyy-MM-dd HH:mm'))
        git push -q origin main
        Write-Output "Publicado."
    } else {
        Write-Output "Sin cambios."
    }
} catch {
    Write-Output "ERROR: $_"
    exit 1
} finally {
    Stop-Transcript | Out-Null
}
