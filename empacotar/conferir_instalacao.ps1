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

# Primeiro a 0.7.0, para conferir que atualizar não perde nem relê nada.
$antigo = "$env:RUNNER_TEMP\antigo.exe"
Invoke-WebRequest 'https://github.com/eduardoschdck/lara-search/releases/download/v0.7.0/LaraSearch-0.7.0-Windows.exe' -OutFile $antigo
Rodar $antigo '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
$r = Autoteste
Conferir ($r.versao -eq '0.7.0' -and $r.total -eq 27) 'a 0.7.0 montou o índice'
Rodar $instalador '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
$r = Autoteste
Conferir ($r.versao -ne '0.7.0' -and $r.total_antes -eq 27 -and $r.lidos -eq 0) 'atualizar a partir da 0.7.0 preserva o índice e não relê nada'
Conferir (($r.buscas -join ',') -eq '8,7,6' -and $r.paginas_faltam -eq 0) 'o texto dos escaneados continua lá'
uv run python -m testes.gerar_ficticios $docs --novos
if ($LASTEXITCODE) { throw 'Não criou os arquivos fictícios novos' }
$r = Autoteste
Conferir ($r.total -eq 36 -and $r.lidos -eq 6) 'os formatos novos entram sem reler os antigos'
Conferir (($r.buscas -join ',') -eq '11,7,6' -and $r.paginas_faltam -eq 0) 'o texto das fotos de documentos foi reconhecido'
Remove-Item $dados -Recurse -Force  # daqui em diante, como em um computador novo

Rodar $instalador '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
Conferir (Test-Path $exe) 'programa instalado na pasta do usuário'
Conferir (Test-Path "$([Environment]::GetFolderPath('Desktop'))\Lara Search.lnk") 'ícone na área de trabalho'

$r = Autoteste
Conferir ($r.total -eq 36 -and $r.pendentes -eq 0) 'leu os 36 arquivos, e a foto de família ficou de fora'
Conferir ($r.erros -eq 7 -and $r.escaneados -eq 0 -and $r.paginas_faltam -eq 0) 'separou os não lidos e leu as páginas escaneadas'
Conferir (($r.buscas -join ',') -eq '11,7,6') 'as três buscas acharam tudo, inclusive no escaneado e nos mapas'
Conferir ($r.vencimentos -eq 4) 'achou os vencimentos'

$donos = (Get-Acl $dados).Access | ForEach-Object { $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value } | Sort-Object -Unique
$eu = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
Conferir (-not ($donos | Where-Object { $_ -notin @($eu, 'S-1-5-18') })) 'índice só para o usuário'
$registro = Get-Content "$dados\registro.txt" -Raw
Conferir ($registro -match 'motivo=senha' -and $registro -notmatch 'docx|Jo.o|123456') 'registro sem dados pessoais'

# A pergunta sobre abrir sozinho ficaria esperando um clique.
Set-Content "$dados\preferencias.json" '{"perguntou_inicio": true, "explicou_x": true}' -Encoding ascii

# Abre a janela de verdade.
$p = Start-Process $exe -PassThru
$titulo = ''
foreach ($i in 1..60) { Start-Sleep -Milliseconds 500; $p.Refresh(); $titulo = $p.MainWindowTitle; if ($titulo) { break } }
Conferir (-not $p.HasExited -and $titulo -eq 'Lara Search') "janela aberta com o título '$titulo'"
$null = $p.CloseMainWindow()
Conferir ($p.WaitForExit(30000)) 'janela fecha'
Start-Sleep 2
Conferir (-not (Get-Process LaraSearch -ErrorAction Ignore)) 'nenhum processo ficou para trás'

# Com "Iniciar com o Windows": começa escondido, aparece ao clicar no ícone e o X só esconde.
function Titulo($p) { $p.Refresh(); $p.MainWindowTitle }
function Esperar($condicao) { foreach ($i in 1..60) { if (& $condicao) { return $true }; Start-Sleep -Milliseconds 500 }; $false }
$run = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
if (-not (Test-Path $run)) { $null = New-Item $run -Force }
Set-ItemProperty $run 'LaraSearch' "`"$exe`" --escondido"
$p = Start-Process $exe -ArgumentList '--escondido' -PassThru
$null = $p.Handle
Start-Sleep 8
Conferir (-not $p.HasExited -and -not (Titulo $p)) 'começa escondido'
Rodar $exe '--abrir'
Conferir (Esperar { (Titulo $p) -eq 'Lara Search' }) 'abrir de novo mostra a janela que estava escondida'
$null = $p.CloseMainWindow()
Conferir (Esperar { -not (Titulo $p) }) 'o X esconde a janela'
Start-Sleep 2
Conferir (-not $p.HasExited) 'e o programa continua aberto'
Stop-Process $p -Force
Conferir (Esperar { -not (Get-Process LaraSearch -ErrorAction Ignore) }) 'encerrado à força, não deixa processos para trás'

Rodar $instalador '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
$r = Autoteste
Conferir ($r.total_antes -eq 36) 'instalar por cima preserva o índice'
Conferir ((Get-ItemProperty $run).LaraSearch) 'instalar por cima mantém o início com o Windows'

Rodar "$env:LOCALAPPDATA\Programs\Lara Search\unins000.exe" '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
foreach ($i in 1..20) { if (-not (Test-Path $exe)) { break }; Start-Sleep 1 }
Conferir (-not (Test-Path $exe)) 'desinstala'
Conferir (Esperar { -not (Get-ItemProperty $run).LaraSearch }) 'desinstalar tira o início com o Windows'
Conferir (Test-Path "$dados\indice.db") 'desinstalar sem perguntar preserva o índice'
