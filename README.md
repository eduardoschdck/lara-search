<div align="center">

<img src="docs/imagens/icone.png" width="112" alt="Ícone do Lara Search">

# Lara Search

**Encontre seus documentos pelo que você lembra deles: um nome, um CPF, uma matrícula. Feito para quem não é técnico.**

[![Instalador do Windows](https://github.com/eduardoschdck/lara-search/actions/workflows/instalador.yml/badge.svg)](https://github.com/eduardoschdck/lara-search/actions/workflows/instalador.yml)
[![Versão](https://img.shields.io/github/v/release/eduardoschdck/lara-search?label=vers%C3%A3o)](https://github.com/eduardoschdck/lara-search/releases/latest)
[![Licença: GPL-3.0](https://img.shields.io/badge/licen%C3%A7a-GPL--3.0-117a52)](LICENSE)

[Baixar](https://github.com/eduardoschdck/lara-search/releases/latest) · [Instalar no Windows 11](#instalar-no-windows-11) · [Instalar no Mac](#instalar-no-mac) · [Relatar um problema](https://github.com/eduardoschdck/lara-search/issues)

</div>

![Busca por um CPF fictício, com oito arquivos encontrados](docs/imagens/busca.png)

<sub>Todas as pessoas, CPFs, CNPJs e documentos das imagens são inventados.</sub>

## Propósito

Quem trabalha com documentos acumula anos de contratos, escrituras, certidões e planilhas em pastas que só fazem sentido para quem as criou. Na hora de achar um papel, a pessoa lembra o nome do cliente, o CPF ou a matrícula do imóvel, mas não o nome do arquivo.

O Lara Search nasceu para resolver isso para alguém que não é técnico. Você digita o que lembra, e ele mostra os arquivos, o trecho encontrado e onde cada um está.

Quatro ideias guiam o projeto:

- **Simplicidade:** uma tela, botões com nome e avisos em português simples. Se uma função precisar de manual, ela ainda não está pronta.
- **Documentos brasileiros:** CPF, CNPJ, matrícula de imóvel e telefone são encontrados com ou sem pontuação.
- **Privacidade:** a leitura e a busca acontecem no seu computador, sem internet, sem conta e sem coleta de dados.
- **Cuidado com os arquivos:** o programa só lê. Ele nunca altera, move nem apaga documentos.

> [!NOTE]
> O projeto está em fase de testes. O instalador é conferido automaticamente no Windows Server, mas ainda faltam testes em computadores comuns com Windows 11.

## Para quem ele foi feito

Para quem guarda anos de contratos, escrituras, certidões e planilhas e não quer aprender um programa complicado para achar um deles. Também serve para quem cuida do computador dos pais, de um escritório pequeno ou de um cartório.

### Em que ele é diferente

Já existem bons buscadores de conteúdo, como o [AnyTXT Searcher](https://anytxt.net), o [DocFetcher](https://docfetcher.sourceforge.net) e o [Recoll](https://www.recoll.org). Eles são gerais e atendem muitos tipos de arquivo e de uso. O Lara Search faz menos coisas, com foco em documentos brasileiros e em pessoas sem conhecimento técnico.

| Se você precisa de... | Melhor escolha |
|---|---|
| Achar documentos por nome, CPF, CNPJ, matrícula ou telefone | Lara Search |
| Reunir os documentos de uma pessoa, empresa ou imóvel pelo CPF, CNPJ ou matrícula | Lara Search |
| Ver contratos e certidões que estão para vencer | Lara Search |
| Um programa simples para alguém que não é técnico | Lara Search |
| Buscar em e-books, código-fonte ou formatos menos comuns | Um buscador geral |
| Usar expressões regulares ou busca avançada | Um buscador geral |

## O que ele faz

| Recurso | Como funciona |
|---|---|
| **Busca pelo conteúdo** | Procura nomes, números e palavras, sem ligar para acentos ou maiúsculas. Entre aspas, procura a frase exata. |
| **CPF, CNPJ e matrícula** | `123.456.789-09` e `12345678909` dão o mesmo resultado. Recupera zeros que o Excel apagou e aceita CNPJ com letras. |
| **Telefones** | `(48) 99999-1234`, `48999991234` e `99999-1234` se encontram, com ou sem DDD. |
| **Documentos escaneados** | Reconhece o texto de PDFs em imagem, em português e sem internet. |
| **Fotos de documentos** | Encontra pelo texto fotos (JPG e PNG) de RG, contratos e recibos. Fotos sem texto de documento, como as de família, ficam fora da busca. |
| **Ver antes de abrir** | Mostra a página do PDF, a foto, o texto do Word ou as linhas da planilha, com o que você buscou marcado. |
| **Você quis dizer** | Sugere grafias parecidas que existem nos seus documentos, como "Souza" para "Sousa". |
| **Copiar arquivo** | Copia o documento para você colar em uma pasta, no e-mail ou em uma conversa. |
| **Atualização automática** | Com o programa aberto, confere os discos de tempos em tempos e lê o que mudou. No Windows, pode abrir sozinho com o computador. |
| **Pen drives e HDs externos** | Pergunta antes de incluir cada um. Depois, os documentos continuam na busca mesmo com ele desconectado, com o nome do pen drive em que estão. |
| **Ficha** | Reúne os documentos de um CPF, um CNPJ ou uma matrícula, com nomes próximos e vencimentos. |
| **Vencimentos** | Lista datas de vencimento encontradas em contratos, certidões e planilhas. |
| **Mapas** | Lê arquivos do Google Earth e abre o lugar no mapa. |
| **Filtros e ordem** | Por data, tipo e nome do arquivo; por relevância, data ou ordem alfabética. |

**Arquivos lidos:** Word (`.docx`, `.docm`, `.doc`), Excel (`.xlsx`, `.xlsm`, `.xlsb`, `.xls`), PowerPoint (`.pptx`, `.pptm`, `.ppsx`, `.ppt`, `.pps`), PDF, LibreOffice (`.odt`, `.ods`, `.odp`), texto simples (`.txt`), fotos (`.jpg`, `.jpeg`, `.png`) e Google Earth (`.kml`, `.kmz`).

<details>
<summary><b>Ver mais telas</b></summary>

![Página de um PDF fictício vista sem abrir o arquivo](docs/imagens/ver.png)

![Ficha de um CPF fictício](docs/imagens/ficha.png)

![Lista de vencimentos](docs/imagens/vencimentos.png)

</details>

> [!IMPORTANT]
> A ficha, os vencimentos e o texto dos escaneados e das fotos são obtidos automaticamente e podem ter falhas. Confira sempre no documento original.

## Instalar no Windows 11

**Você precisa de:** Windows 11 (ou Windows 10, versão 1809 ou mais nova) de 64 bits. Não é preciso senha de administrador.

1. Abra a [página da versão mais recente](https://github.com/eduardoschdck/lara-search/releases/latest).
2. Em **Assets**, clique no arquivo que termina em **`-Windows.exe`**.
3. Se o navegador avisar que o arquivo não é baixado com frequência, confira se ele veio desta página e escolha a opção de **manter** o arquivo.
4. Abra a pasta **Downloads** e dê dois cliques no arquivo.
5. Se aparecer **"O Windows protegeu o computador"**, clique em **Mais informações** e depois em **Executar assim mesmo**. [Por que esse aviso aparece?](#por-que-aparece-um-aviso-de-segurança)
6. Siga as telas do instalador. No fim, deixe marcado **Abrir o Lara Search agora**.

O ícone fica na Área de Trabalho e no menu Iniciar.

> [!WARNING]
> Se o **Controle Inteligente de Aplicativos** do Windows 11 bloquear o instalador sem dar a opção de continuar, não desligue essa proteção só por causa do Lara Search. Por enquanto, o programa não pode ser instalado nesse computador.

**Atualizar:** feche o Lara Search e instale a versão nova por cima. Se ele estiver só com o ícone perto do relógio, clique no ícone e escolha **Fechar de verdade**. O que já foi lido é aproveitado.

**Desinstalar:** abra **Configurações → Aplicativos → Aplicativos instalados**, procure **Lara Search** e escolha **Desinstalar**. O programa pergunta se você também quer apagar o índice de busca. Seus documentos nunca são apagados.

## Instalar no Mac

**Você precisa de:** Mac com chip Apple (M1 ou mais novo, ou da linha A) e macOS 26 ou mais novo. Para ver isso, abra o menu **Apple → Sobre Este Mac**.

1. Abra a [página da versão mais recente](https://github.com/eduardoschdck/lara-search/releases/latest).
2. Em **Assets**, clique no arquivo que termina em **`-Mac.zip`**.
3. Abra a pasta **Downloads**. Se o arquivo ainda terminar em `.zip`, dê dois cliques nele.
4. Arraste o **Lara Search** para a pasta **Aplicativos**.
5. Abra o Lara Search pela pasta Aplicativos. Na primeira vez, o macOS vai avisar que não conseguiu verificar o aplicativo. Feche o aviso **sem** mover para o Lixo.
6. Abra **Ajustes do Sistema → Privacidade e Segurança**, desça até **Segurança** e clique em **Abrir Mesmo Assim**, ao lado do nome Lara Search. Confirme com a sua senha.
7. Quando o macOS pedir acesso a pastas como Documentos, Mesa e Downloads, permita as que você quer incluir na busca.

Os passos 5 e 6 só são necessários uma vez para cada versão instalada.

**Atualizar:** feche o Lara Search e arraste a versão nova para Aplicativos, escolhendo **Substituir**.

**Desinstalar:** arraste o Lara Search de Aplicativos para o Lixo. Para apagar também o índice, no Finder escolha **Ir → Ir para a Pasta**, digite `~/Library/Application Support` e apague a pasta **Lara Search**.

## Primeiros passos

1. Ao abrir, o programa começa a ler os discos internos do computador. Pen drives e HDs externos só entram se você quiser. Uma barra mostra o progresso.
2. **Você já pode buscar durante a leitura.** Os resultados aumentam conforme ela avança.
3. Os documentos escaneados e as fotos ficam para o fim, porque demoram mais. Com milhares de fotos, a primeira leitura pode levar horas, mas a busca já funciona.
4. Para ler só uma pasta, use **Onde procurar → Só em uma pasta**.
5. No Windows, o programa pergunta uma vez se deve abrir sozinho quando o computador ligar. Se você aceitar, o X só esconde a janela, e ele continua perto do relógio. Para sair, use **Mais → Fechar de verdade**. A opção pode ser mudada em **Mais → Iniciar com o Windows**.

| Digite | Para encontrar |
|---|---|
| `joão silva` | Arquivos com as duas palavras, em qualquer ordem |
| `"joão da silva"` | A frase exata |
| `contr silv` | Palavras que começam assim, como "contrato" e "Silva" |
| `123.456.789-09` | Um CPF, com ou sem pontos no documento |
| `matrícula 12.345` | Uma matrícula de imóvel |
| `(48) 99999-1234` | Um telefone, escrito de qualquer jeito |

## Privacidade e segurança

- **Seus arquivos são abertos só para leitura.** O programa nunca altera, move nem apaga documentos.
- **O conteúdo não sai do computador.** Não há telemetria, e o programa não se atualiza sozinho pela internet. Há uma única exceção, e só quando você clica: sem um programa de mapas instalado, **Ver no mapa** abre a coordenada no Google Maps.
- **O índice contém o texto dos seus documentos.** Ele fica na sua pasta de usuário, com acesso restrito à sua conta, mas não é criptografado. Um administrador do computador ainda pode conseguir acessá-lo.
- **Os registros de erro** não guardam conteúdo, nomes de arquivo nem o que você buscou.
- **O diagnóstico** de **Mais → Preciso de ajuda** só tem totais e códigos. Você lê o texto antes de salvar, e nada é enviado.

O índice fica em `%LOCALAPPDATA%\Lara Search` no Windows e em `~/Library/Application Support/Lara Search` no Mac.

## Perguntas frequentes

### Por que aparece um aviso de segurança?

O Lara Search ainda não tem assinatura digital, um certificado pago que identifica quem fez o programa. Sem ela, o Windows e o macOS avisam que não conhecem a origem. Baixe sempre desta página. Se quiser conferir o arquivo, compare o código SHA-256 dele com o publicado na versão.

### Ele lê pen drives, HDs externos e a nuvem?

Pen drives, cartões e HDs externos, sim. Ao conectar, o programa pergunta se deve incluir. O texto dos documentos fica guardado neste computador, mesmo depois de retirar. Para apagar, use **Onde procurar → Pen drives e HDs externos → Tirar da busca**. Pastas de rede e celulares ainda não são lidos.

Arquivos do OneDrive ou do iCloud que estão só na nuvem não são abertos, para não forçar o download: eles aparecem apenas pelo nome.

### Uma foto de documento não aparece. Por quê?

O programa só mostra fotos em que reconhece texto de documento. Fotos tremidas, escuras, de longe ou com texto à mão podem ficar de fora. As fotos do iPhone no formato HEIC ainda não são lidas.

### Um arquivo não aparece. O que fazer?

Clique em **Mais → Arquivos não lidos** para ver se ele tem senha, está danificado ou não pôde ser reconhecido. Se for novo, clique em **Mais → Atualizar agora**. Texto escrito à mão e cópias muito apagadas costumam não ser reconhecidos.

## Para desenvolvedores

O projeto usa Python 3.12, PySide6, SQLite FTS5 e Tesseract. Você precisa do [Git](https://git-scm.com) e do [uv](https://docs.astral.sh/uv/), que instala o Python certo sozinho.

```bash
git clone https://github.com/eduardoschdck/lara-search.git
cd lara-search
uv sync
uv run python -m lara_search
```

Para experimentar sem usar seus documentos, crie arquivos fictícios e escolha essa pasta em **Onde procurar**:

```bash
uv run python -m testes.gerar_ficticios dados_ficticios
```

Testes e empacotamento:

```bash
uv run python -m pytest -n 4
uv run pyinstaller --noconfirm empacotar/lara.spec
```

O instalador do Windows é gerado e conferido no [GitHub Actions](.github/workflows/instalador.yml): instala, busca, atualiza por cima e desinstala.

| Pasta | O que há nela |
|---|---|
| `lara_search/nucleo` | Leitura dos arquivos, índice, busca, OCR, mapas, vencimentos e ficha |
| `lara_search/plataforma` | O que é específico do Windows ou do Mac |
| `lara_search/tela` | Interface |
| `empacotar` | Ícones, PyInstaller e Inno Setup |
| `testes` | Testes e gerador de arquivos fictícios |

As decisões técnicas estão em [PROJETO.md](PROJETO.md).

## Próximos passos

- [ ] Fotos do iPhone (HEIC)
- [ ] Assinatura digital dos instaladores

## Como contribuir

Relatos de problemas e sugestões são bem-vindos nas [Issues](https://github.com/eduardoschdck/lara-search/issues). Diga a versão do sistema, o que você fez e o que apareceu na tela.

**Nunca envie documentos reais, CPFs, nomes de clientes nem imagens com esses dados.** As Issues são públicas. Reproduza o problema com um arquivo inventado.

Para mudanças no código, abra uma Issue antes, para combinarmos o caminho. Os testes precisam passar e usar só dados fictícios.

## Licença

Distribuído sob a [GNU GPL, versão 3](LICENSE). Você pode usar, estudar, modificar e distribuir. Quem distribuir uma versão modificada precisa oferecer o código sob a mesma licença. O programa é fornecido sem garantia.

O Lara Search usa componentes de outros projetos, cada um com a própria licença: [Qt for Python](https://doc.qt.io/qtforpython-6/) (LGPL-3.0), [Tesseract](https://github.com/tesseract-ocr/tesseract) e seus [dados de português](https://github.com/tesseract-ocr/tessdata_fast) (Apache-2.0), [tesserocr](https://github.com/sirfz/tesserocr) (MIT), [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) (BSD-3-Clause e Apache-2.0), [python-calamine](https://github.com/dimastbk/python-calamine) (MIT), [olefile](https://github.com/decalage2/olefile) (BSD) e [defusedxml](https://github.com/tiran/defusedxml) (PSF).

Google Earth, Google Maps, Windows, Word, Excel e macOS são marcas de seus respectivos donos. Este projeto não tem ligação com eles.
