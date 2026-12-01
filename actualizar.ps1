# Actualiza las ofertas, regenera la pagina y la publica en GitHub Pages.
# Corre cada 6 horas desde el Programador de tareas de Windows (tarea "OfertasBlackFriday", ventana oculta).
# Usa Python + Microsoft Edge (sin Node.js).
# Publica al terminar cada grupo de tiendas, para que un corte no pierda lo ya extraido.
$ErrorActionPreference = 'Continue'
$root = $PSScriptRoot
$tools = Join-Path $root 'herramientas'
$log = Join-Path $root 'actualizar.log'
$logAnterior = Join-Path $root 'actualizar.anterior.log'
$env:PYTHONIOENCODING = 'utf-8'

# Si la corrida anterior no llego a su marca de cierre, se conserva su log y se avisa.
$avisoPrevio = $null
if (Test-Path $log) {
    $cola = (Get-Content $log -Tail 5 -ErrorAction SilentlyContinue) -join "`n"
    if ($cola -notmatch 'FIN DE CORRIDA') {
        Copy-Item $log $logAnterior -Force
        $avisoPrevio = 'AVISO: la corrida anterior no termino (log guardado en actualizar.anterior.log).'
    }
}
Start-Transcript -Path $log -Force | Out-Null
if ($avisoPrevio) { Write-Output $avisoPrevio }

# Minimo de ofertas para aceptar la extraccion de cada tienda; si queda por debajo, se conservan los datos anteriores.
$minimos = [ordered]@{ 'amazon' = 20; 'falabella' = 20; 'alkosto' = 10; 'ktronix' = 10; 'homecenter' = 20 }

function Validar([string[]]$tiendas) {
    foreach ($t in $tiendas) {
        $n = 0
        try { $n = @(Get-Content "$t.json" -Raw -Encoding UTF8 | ConvertFrom-Json).Count } catch {}
        Write-Output "$t : $n ofertas"
        if ($n -lt $minimos[$t] -and (Test-Path "$t.json.bak")) {
            Write-Output "  -> extraccion incompleta, se conservan los datos anteriores"
            Copy-Item "$t.json.bak" "$t.json" -Force
        }
        Remove-Item "$t.json.bak" -ErrorAction SilentlyContinue
    }
}

function Publicar([string]$etiqueta) {
    Set-Location $tools
    python gen.py
    if ($LASTEXITCODE -ne 0) { throw "Fallo la generacion de la pagina" }
    Set-Location $root
    git add docs historial herramientas/*.json herramientas/*.py actualizar.ps1 .gitignore
    git diff --cached --quiet
    if ($LASTEXITCODE -ne 0) {
        git commit -q -m ("Actualizacion de ofertas " + (Get-Date -Format 'yyyy-MM-dd HH:mm') + " ($etiqueta)")
        git pull -q --rebase --autostash origin main
        git push -q origin main
        if ($LASTEXITCODE -ne 0) { throw "Fallo el push a GitHub" }
        Write-Output "Publicado ($etiqueta)."
    } else {
        Write-Output "Sin cambios ($etiqueta)."
    }
}

try {
    Set-Location $tools
    try {
        $trm = [double](Invoke-RestMethod 'https://open.er-api.com/v6/latest/USD').rates.COP
        $env:TRM = $trm.ToString([Globalization.CultureInfo]::InvariantCulture)
    } catch { $env:TRM = '3600' }
    foreach ($t in $minimos.Keys) { if (Test-Path "$t.json") { Copy-Item "$t.json" "$t.json.bak" -Force } }

    # Cada grupo: script de extraccion y tiendas que produce.
    python -u amazon.py
    Set-Location $tools; Validar @('amazon');  Publicar 'amazon'
    Set-Location $tools; python -u falabella.py
    Validar @('falabella', 'homecenter');      Publicar 'falabella+homecenter'
    Set-Location $tools; python -u alkosto.py
    Validar @('alkosto', 'ktronix');           Publicar 'alkosto+ktronix'
} catch {
    Write-Output "ERROR: $_"
    Write-Output "FIN DE CORRIDA (con error)"
    Stop-Transcript | Out-Null
    exit 1
}
Write-Output "FIN DE CORRIDA (ok)"
Stop-Transcript | Out-Null

