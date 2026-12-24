# Instala, confere, reinstala por cima e desinstala. Usado no GitHub Actions, só com arquivos fictícios.
$ErrorActionPreference = 'Stop'
$instalador = (Get-ChildItem 'dist\Instalar Lara Search*.exe').FullName
$exe = "$env:LOCALAPPDATA\Programs\Lara Search\LaraSearch.exe"
$dados = "$env:LOCALAPPDATA\Lara Search"
$docs = "$env:RUNNER_TEMP\ficticios"
$saida = "$env:RUNNER_TEMP\resultado.json"

function Rodar($programa, $argumentos) {
    $p = Start-Process $programa -ArgumentList $argumentos -PassThru
    $null = $p.Handle  # sem isto o código de saída vem vazio
    if (-not $p.WaitForExit(240000)) { $p.Kill(); throw "Demorou demais: $programa" }
    if ($p.ExitCode -ne 0) { throw "Falhou com código $($p.ExitCode): $programa" }
}
function Conferir($condicao, $texto) {
    if (-not $condicao) { throw "FALHOU: $texto" }
    Write-Host "ok: $texto"
}
function Autoteste {
    Remove-Item $saida -ErrorAction Ignore
    Rodar $exe "--autoteste `"$docs`" `"$saida`" 123.456.789-09 12.345 `"joao silva`""
    Get-Content $saida -Raw | Write-Host
    Get-Content $saida -Raw | ConvertFrom-Json
}

uv run python -m testes.gerar_ficticios $docs
if ($LASTEXITCODE) { throw 'Não criou os arquivos fictícios' }

Rodar $instalador '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
Conferir (Test-Path $exe) 'programa instalado na pasta do usuário'
Conferir (Test-Path "$([Environment]::GetFolderPath('Desktop'))\Lara Search.lnk") 'ícone na área de trabalho'

$r = Autoteste
Conferir ($r.total -eq 27 -and $r.pendentes -eq 0) 'leu os 27 arquivos'
Conferir ($r.erros -eq 7 -and $r.escaneados -eq 0 -and $r.paginas_faltam -eq 0) 'separou os não lidos e leu as páginas escaneadas'
Conferir (($r.buscas -join ',') -eq '8,7,6') 'as três buscas acharam tudo, inclusive no escaneado e nos mapas'
Conferir ($r.vencimentos -eq 4) 'achou os vencimentos'

$donos = (Get-Acl $dados).Access | ForEach-Object { $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value } | Sort-Object -Unique
$eu = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
Conferir (-not ($donos | Where-Object { $_ -notin @($eu, 'S-1-5-18') })) 'índice só para o usuário'
$registro = Get-Content "$dados\registro.txt" -Raw
Conferir ($registro -match 'motivo=senha' -and $registro -notmatch 'docx|Jo.o|123456') 'registro sem dados pessoais'

# Abre a janela de verdade.
$p = Start-Process $exe -PassThru
$titulo = ''
foreach ($i in 1..60) { Start-Sleep -Milliseconds 500; $p.Refresh(); $titulo = $p.MainWindowTitle; if ($titulo) { break } }
Conferir (-not $p.HasExited -and $titulo -eq 'Lara Search') "janela aberta com o título '$titulo'"
$null = $p.CloseMainWindow()
Conferir ($p.WaitForExit(30000)) 'janela fecha'
Start-Sleep 2
Conferir (-not (Get-Process LaraSearch -ErrorAction Ignore)) 'nenhum processo ficou para trás'

Rodar $instalador '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
$r = Autoteste
Conferir ($r.total_antes -eq 27) 'instalar por cima preserva o índice'

Rodar "$env:LOCALAPPDATA\Programs\Lara Search\unins000.exe" '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
foreach ($i in 1..20) { if (-not (Test-Path $exe)) { break }; Start-Sleep 1 }
Conferir (-not (Test-Path $exe)) 'desinstala'
Conferir (Test-Path "$dados\indice.db") 'desinstalar sem perguntar preserva o índice'
