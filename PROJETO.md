# Lara Search

Programa para Windows 11 que encontra arquivos pelo conteúdo (nome de pessoa, CPF, CNPJ, matrícula de imóvel ou qualquer palavra) e filtra por data. Feito para quem não é técnico.

**Situação:** plano aprovado em 2026-12-24. Etapa 1 aprovada. Etapa 2: falta o retorno do teste em um Windows 11. Etapa 3 começada a pedido do desenvolvedor: o programa lê todos os discos internos, mostra o progresso e onde está cada arquivo. A versão 0.6.0 acrescentou atualização automática, início com o Windows, "Ver", "Você quis dizer", "Copiar arquivo" e "Preciso de ajuda". Publicada em 2026-12-25; falta o teste em um Windows 11. A versão 0.7.0 acrescenta pen drives e HDs externos, a última parte da etapa 3. Publicada em 2026-12-25; falta o teste com pen drives de verdade no Windows 11. A versão 0.8.0 acrescenta fotos de documentos, PowerPoint, texto simples e LibreOffice. Publicada em 2026-12-25; falta o teste em um Windows 11.

## Como trabalhar neste projeto

- O desenvolvedor tem pouca experiência com programação assistida. Explique em português simples, um passo por vez.
- Uma etapa de cada vez. Ao fim de cada uma: rodar os testes, dizer como testar e esperar o ok.
- Desenvolvimento no Mac, depois teste em um Windows.
- Dizer sempre o que não pôde ser testado no Mac.
- E-mail está fora do escopo.
- Critério para funções novas: "Uma função só entra se ajudar uma pessoa leiga a achar, reconhecer ou usar um documento, sem exigir explicação".

## Regras que não podem ser quebradas

1. Nunca alterar, mover ou apagar arquivos do usuário, incluindo o "Meus lugares". Abrir sempre só para leitura.
2. Leitura, OCR, índice e busca funcionam offline. Nenhum conteúdo sai do computador: sem telemetria e sem atualização automática pela internet. Única exceção: "Ver no mapa", sem programa de KML instalado, abre a coordenada no navegador.
3. O índice fica na pasta do usuário do Windows (`%LOCALAPPDATA%\Lara Search`), com permissão só para ele.
4. Registros de erro nunca contêm conteúdo, CPF, CNPJ, matrícula, termos buscados nem o texto bruto de exceções (que pode citar conteúdo). Gravar tipo do erro e código do motivo. Nomes de arquivo podem conter dados pessoais: aparecem na tela de diagnóstico, mas não nos registros exportados.
5. Testes só com dados fictícios. Nenhum arquivo real entra no repositório.
6. O repositório é público desde 2026-12-25, com licença GPL-3.0. Conferir se não há dado pessoal antes de cada envio.
7. Nenhum terminal ou erro técnico visível para o usuário final.

## Comandos

O `uv` fica em `~/.local/bin/uv`. O ambiente Python fica em `.venv`.

- Abrir o programa: `.venv/bin/python -m lara_search`
- Testes: `.venv/bin/python -m pytest -n 6`
- Criar arquivos fictícios: `.venv/bin/python -m testes.gerar_ficticios dados_ficticios`
- Medir com 50 mil arquivos (uns 2 minutos): `.venv/bin/python -m testes.medir_volume PASTA_TEMPORARIA`
- `LARA_SEARCH_DADOS` troca a pasta do índice (útil em testes).

## Versão e instalador

- A versão fica em `lara_search/__init__.py` e em `pyproject.toml`. Aumentar as duas juntas a cada instalador novo.
- `empacotar/lara.spec` (PyInstaller) e `empacotar/instalador.iss` (Inno Setup). O `AppId` do instalador nunca muda: é o que permite instalar por cima.
- `.github/workflows/instalador.yml` roda a cada envio para `main`: testes, programa, instalador e `empacotar/conferir_instalacao.ps1`, que atualiza a partir da 0.7.0, instala, busca, abre a janela, confere o início escondido, reinstala por cima e desinstala.
- No Mac, o mesmo `lara.spec` cria `dist/Lara Search.app`, só para o desenvolvedor testar. Instalar: copiar para `/Applications`.
- `LaraSearch --autoteste PASTA RESULTADO.json TERMO...` confere o programa empacotado sem abrir janela e grava só contagens.
- O instalador não tem assinatura digital: o SmartScreen avisa, e o Controle Inteligente de Aplicativos do Windows 11, se estiver ligado, pode bloquear sem opção de continuar.
- Downloads públicos: aba Releases, com `LaraSearch-VERSÃO-Windows.exe` (do GitHub Actions) e `LaraSearch-VERSÃO-Mac.zip` (chip Apple, macOS 26). Atualizar o README quando os requisitos mudarem.
- As cores da tela vêm da paleta do ícone e ficam todas em `lara_search/tela/estilo.py`.
- O ícone é desenho do desenvolvedor: `empacotar/lara-search-icone.webp`. `empacotar/criar_icone.py` gera o `.ico` e o `.png` a partir dele.
- Ao desinstalar, pergunta se apaga o índice. O padrão é não.

## Decisões técnicas

| Assunto | Decisão | Motivo |
|---|---|---|
| Linguagem e tela | Python 3.12 e PySide6 | Mesmo código no Mac e no Windows |
| Índice | SQLite FTS5, um registro por arquivo | "Todas as palavras" vale para o arquivo inteiro |
| Texto extraído | Guardado comprimido, com mapa de posição (página, aba, célula) | Permite mostrar o trecho mesmo com o pen drive desconectado |
| Word .docx | Leitura direta do XML | Cobre tabelas, cabeçalhos, rodapés e caixas de texto |
| Word .doc | Leitor próprio sobre `olefile` | Não depende de abrir o Word. Reserva: Word instalado, só no Windows |
| Excel .xlsx e .xls | `python-calamine` | Um leitor para os dois formatos |
| PowerPoint e LibreOffice | Leitores próprios (`apresentacoes.py`); `.ods` pelo `python-calamine` | Não depende de outro programa. No `.ppt` antigo não se sabe o número do slide |
| Fotos | Abertas pelo Qt (`fotos.py`) e lidas pelo mesmo OCR | Já vem no programa e corrige a posição anotada pelo celular |
| PDF | `pypdfium2` | Rápido e com licença permissiva (o PyMuPDF é AGPL) |
| OCR | Tesseract pelo pacote `tesserocr`, com `lara_search/ocr/por.traineddata` (tessdata_fast) | Funciona offline e dentro do próprio processo leitor, sem outro programa |
| Instalador | PyInstaller (pasta) + Inno Setup, no GitHub Actions com Windows | Instala por usuário, sem senha de administrador |

### Processos

- **Tela:** só consulta o índice.
- **Indexador:** processo separado, baixa prioridade, único que grava no índice.
- **Leitor:** processo descartável com tempo limite. Se um arquivo travar, é encerrado, o arquivo é registrado e a fila continua.
- A fila fica no banco, para retomar depois de desligar. OCR tem fila própria, depois dos demais.

### Regras de busca

- Texto normalizado sem acentos e sem maiúsculas. Palavras incompletas valem pelo começo: "silv" acha "Silva", "ilva" não.
- Números são buscados inteiros, com pontuação ignorada. Um CPF digitado pela metade não encontra nada.
- CPF/CNPJ: além do texto normal, gravar uma forma canônica sem pontuação. CNPJ aceita letras nas 12 primeiras posições.
- Excel: número menor que 11 ou 14 dígitos recebe zeros à esquerda e só vira CPF/CNPJ se os dígitos verificadores conferirem.
- Só vira CPF ou CNPJ o que tem a pontuação própria, está todo junto, está só com espaços (e só números) ou tem dígitos verificadores certos. O resto é texto comum ("dez/2024 15"). Fora da pontuação própria, os pedaços soltos também são guardados.
- Telefone (`telefones()`): guarda termos internos `xtel` (com e sem DDD) e `xtels` (escrito sem DDD). Busca com DDD acha o mesmo DDD e quem anotou sem DDD; busca sem DDD acha qualquer DDD. Só soma resultados: "5000 6000" continua valendo como dois números.
- CPF ou CNPJ pela metade (`incompleto()`): a tela explica que é preciso o número inteiro. Na dúvida, só explica quando nada foi encontrado.
- "de", "da", "do", "dos", "das" e "e" são ignorados fora das aspas. Entre aspas, a frase é exata.
- O nome do arquivo também entra na busca. Arquivo não lido (senha, danificado, escaneado) aparece pelo nome, com aviso.
- Ao mudar os leitores ou a normalização, aumentar `VERSAO_LEITOR` em `documento.py`: os arquivos são relidos sozinhos.
- Um número de 11 dígitos pode ser CPF ou celular: buscar sem tentar adivinhar.
- Matrícula: "12.345" e "12345" têm a mesma forma canônica. Valores com centavos ("12.345,00") não contam como matrícula. Sobe na lista quem tem "matrícula", "matr." ou "mat." por perto, ou no título da coluna do Excel (termo interno `matx`).
- Campo "Nome do arquivo" é opcional e soma com o principal: o arquivo precisa atender aos dois. Arquivo novo já é achado pelo nome antes de ser lido.
- Ordem alfabética sem acentos e com "2" antes de "10" (`ordem_nome`).
- Ordem por relevância: palavras juntas primeiro, separadas depois.
- "Você quis dizer" (`sugestao.py`): só com poucos resultados, sem algarismo nem aspas, e depois que os resultados já estão na tela. Nunca entra na lista: é um botão que faz outra busca.

### Ver, ajuda e atualização automática

- "Ver" (`visao.py` e `tela/ver.py`): mostra na hora o texto guardado e troca pelo original, lido em processo separado com limite de 20 segundos. Se não der, fica o texto guardado, com aviso. No PDF mostra a imagem da página; no escaneado, o texto vai embaixo, sem marca na imagem.
- "Preciso de ajuda" (`diagnostico.py`): só totais e códigos. Do registro só passam linhas no formato exato conhecido. O texto aparece antes de salvar.
- Conferência automática: intervalo de 20 vezes o tempo da última conferência, entre 5 minutos e 2 horas; na bateria, 4 vezes maior e um arquivo lido por vez. Até 50 arquivos mudados (`POUCAS`), sem barra de progresso.
- "Iniciar com o Windows": valor `LaraSearch` em `HKCU\...\Run`, com `--escondido`. Ligado, há ícone perto do relógio e o X só esconde. Pergunta uma única vez (`preferencias.json`). O desinstalador apaga o valor.
- Abrir com o programa já aberto cria o arquivo vazio `mostrar` na pasta do índice, e a janela que existe aparece.
- Ações pouco usadas ficam no botão "Mais" do rodapé. No resultado todos os botões aparecem; "Ver no mapa" só nos mapas.

### Escaneados, mapas, vencimentos e ficha

- OCR (`ocr.py`): uma página por tarefa, na tabela `ocr` (texto vazio = nada reconhecido, nulo = falta ler). Só começa quando não há arquivo pendente. Pronta a última página, o arquivo volta para a fila e é gravado com tudo junto. Página com até 400 letras e uma imagem que ocupa mais da metade também passa pelo OCR (carimbo de assinatura digital).
- Correção de números do OCR só quando os dígitos verificadores conferem.
- O Tesseract não aceita acento no caminho no Windows: o leitor entra na pasta do idioma e usa caminho relativo.
- Fotos (`fotos.py`, JPG e PNG): só entra na busca a que tem texto de documento: 6 palavras bem reconhecidas, ou 3 com uma palavra típica ("recibo", "CPF"), ou um CPF/CNPJ válido. As outras ficam com `estado = 'foto'`: não aparecem nem pelo nome, não contam no total nem como "não lidas". Só o diagnóstico diz quantas foram conferidas.
- As fotos são as últimas da fila de OCR. Durante uma leitura longa, a conferência automática interrompe, lê os arquivos novos e depois continua.
- HEIC (iPhone) não é lido.
- Mapas (`mapas.py`): um registro por arquivo, com posição por item. "Ver no mapa" grava uma cópia só do item em `ver no mapa.kml`, na pasta do índice, e nunca toca no original. "Meus lugares" é lido em `AppData\LocalLow\Google\GoogleEarth`.
- Vencimentos (`vencimentos.py`): só data com palavra de vencimento junto. Prazo ("válida por 30 dias") só vira data se houver um único começo claro; aparece como "calculada". Na dúvida, não mostra. A tela sempre pede para conferir.
- Ficha (`ficha.py`): CPF, CNPJ ou matrícula. Mostra o que aparece por perto, sem afirmar quem é dono.
- O esquema do banco muda por `_MUDANCAS` em `indice.py`, sem apagar o índice existente.

### Datas

- Criação: a gravada dentro do documento. Se não existir, a do Windows, com o aviso "aproximada".

### Arquivos

- Por padrão entra o computador inteiro: todos os discos e partições internos, com letra ou montados em pasta (`discos()`). Rede e discos virtuais (Google Drive) não entram.
- "Onde procurar" permite limitar a uma pasta (config `lugar`; vazio é o computador inteiro). Isso tira o resto do índice.
- Pastas de sistema, de programas, `AppData` e temporários não são percorridos (`pastas_ignoradas()`).
- Disco interno que não responde ou some continua no índice.
- Mudança detectada por tamanho e data de modificação.
- Motivo temporário (`TEMPORARIOS`: em uso, sumiu, nuvem) não apaga texto, OCR nem vencimentos já guardados. O resultado avisa que pode estar desatualizado, e o indexador tenta de novo sozinho em 5 minutos, dobrando até 1 hora. Os outros motivos apagam o conteúdo antigo.
- Arquivos do OneDrive que estão só na nuvem não são lidos, pois isso forçaria o download (`so_na_nuvem()`, conferido antes de abrir). O texto já guardado de um arquivo que depois foi para a nuvem é mantido. Contam como "não lidos" no diagnóstico.
- Pen drives, cartões e HDs externos (`externos.py`): só entram depois do "Sim" da pessoa, perguntado uma vez para cada um. A resposta e o nome ficam na config `externos`.
- Identificação: número de série do volume e tamanho no Windows, UUID do volume no Mac. Nunca a letra. No índice, o caminho começa com `*` e essa identificação; `real()` e `guardar()` traduzem. Cópias idênticas ligadas juntas: vale a primeira.
- Retirar nunca apaga nada do índice: a varredura confere no fim se os mesmos continuam ligados, e o erro de um arquivo de pen drive retirado o deixa na fila.
- "Tirar da busca" apaga o que é dele com `secure_delete`, para o texto não ficar nas sobras do banco.
- Em FAT, diferença de data em horas cheias é fuso, e não mudança.
- "Só em uma pasta" vale para o computador; os pen drives incluídos continuam.
- O programa só lê, mas o próprio Windows pode anotar em pen drives FAT a data do último acesso.
- Arquivos apagados do disco saem do índice. Arquivos de pen drive desconectado permanecem.

### Organização do código

Dentro de `lara_search/`:

- `nucleo/`: leitura, normalização, índice e busca. Roda em Mac e Windows e não importa nada do Windows.
- `plataforma/`: tudo que é específico do sistema (volumes, prioridade, permissões, abrir arquivo, mostrar na pasta).
- `tela/`: interface.

Na raiz:

- `testes/`: testes e gerador de arquivos fictícios. `--novos` cria os formatos da 0.8.0 à parte, para conferir a atualização.

## Só dá para testar no Windows

Instalador, atualização por cima, ícone, avisos do SmartScreen e antivírus; pen drives; permissão da pasta do índice; início junto com o Windows, ícone perto do relógio e aviso do X; colar o arquivo copiado no WhatsApp, no e-mail e em pastas; notebook na bateria; arquivos do OneDrive só na nuvem; datas de criação do Windows; .doc e .xls gravados por Word e Excel antigos; "Mostrar na pasta"; associação de KML; velocidade no computador do usuário.

## Etapas

- [x] 1. Word, Excel e PDF com texto em uma pasta, busca e filtros de data, no Mac
- [ ] 2. Versão de teste instalável no Windows
- [ ] 3. Computador inteiro, atualização automática, pen drives e diagnóstico
- [ ] 4. OCR dos PDFs escaneados (feito na 0.5.0, falta o ok)
- [ ] 5. Google Earth (feito na 0.5.0, falta o ok)
- [ ] 6. Instalador final e guia de uma página

## Medições

- 2026-12-24, Mac (SQLite 3.51), 100 mil textos fictícios de 500 palavras: buscas entre 1 e 162 ms, índice de 372 MB, sem o texto guardado. Não inclui a leitura dos arquivos nem a montagem do trecho.
- 2026-12-24, mesmo Mac, 50 mil arquivos fictícios pequenos (Word, Excel e PDF): leitura em 77 s com 3 leitores, nova varredura sem mudanças em 0,3 s, índice de 302 MB, buscas com trecho entre 1 e 265 ms.
- 2026-12-25, mesmo Mac, fotos reduzidas a 2400 pontos: de 0,2 a 0,7 s cada uma. 43 imagens sem documento: nenhuma palavra reconhecida. Dos 10 documentos fictícios, os 8 na posição certa foram lidos direto; os 2 virados precisam das tentativas de giro.

## Pendências conhecidas

- .doc: testado só com arquivo gerado pelo Mac, sem cabeçalho nem rodapé. Conferir na etapa 2 com arquivos fictícios salvos pelo Word. O mesmo vale para .doc e .xls com senha.
- `.ppt` antigo: testado só com arquivo montado pelos testes. Falta um salvo pelo PowerPoint, inclusive com senha. LibreOffice e `.pptx` também só com arquivos montados.
- Fotos: medidas só com documentos fictícios montados em computador e paisagens. Falta com fotos de verdade (sombra, dobra, RG plastificado) e o tempo com milhares delas.
- Pen drives e HDs externos: falta testar com aparelhos de verdade no Windows (aviso ao conectar, "Ejetar", retirar no meio da leitura, leitor de cartão, HD grande). No GitHub Actions, o teste usa um disco virtual.
- A primeira leitura do computador inteiro ainda não foi medida em um Windows real.
- Falta conferir em um Windows 11 real: "Abrir", "Mostrar na pasta", avisos do SmartScreen, antivírus e aparência da tela. O GitHub Actions usa Windows Server.
