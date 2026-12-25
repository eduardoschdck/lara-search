"""Frases mostradas na tela e cálculo dos períodos de data."""

import datetime as dt
import os

MOTIVOS = {
    "senha": "Protegido por senha",
    "corrompido": "Arquivo danificado ou em formato desconhecido",
    "vazio": "Arquivo vazio",
    "em_uso": "Aberto em outro programa ou sem permissão de leitura",
    "sumiu": "Não foi encontrado na hora da leitura",
    "nuvem": "Está só na nuvem, e não neste computador",
    "grande": "Grande demais para ser lido",
    "tempo": "Demorou demais para ser lido",
    "ilegivel": "Escaneado, mas nenhum texto foi reconhecido",
    "travou": "Causou uma falha durante a leitura",
}
_SEM_ORIGINAL = {
    "sumiu": "O arquivo não está mais no lugar. Ele pode ter sido movido ou apagado.",
    "nuvem": "O arquivo está só na nuvem. Clique em Abrir para trazê-lo para o computador.",
    "em_uso": "O arquivo está aberto em outro programa, ou não há permissão para ler.",
    "tempo": "O arquivo demorou demais para abrir.",
    "senha": "O arquivo tem senha. Clique em Abrir e digite a senha no programa dele.",
    "mudou": "O arquivo mudou, e esta página não existe mais.",
}


def motivo_original(motivo: str) -> str:
    return _SEM_ORIGINAL.get(motivo, "O arquivo não pôde ser lido agora.")


TIPOS = {"word": "Word", "excel": "Excel", "pdf": "PDF", "mapa": "Mapas", "slides": "PowerPoint", "texto": "Texto simples", "foto": "Foto"}
_LIBREOFFICE = {".odt": "Texto do LibreOffice", ".ods": "Planilha do LibreOffice", ".odp": "Apresentação do LibreOffice"}


def tipo(r) -> str:
    return _LIBREOFFICE.get(os.path.splitext(r.nome)[1].lower()) or TIPOS.get(r.tipo, r.tipo)


def numero(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def data(t: float) -> str:
    try:
        return dt.datetime.fromtimestamp(t).strftime("%d/%m/%Y")
    except (OSError, OverflowError, ValueError):
        return "desconhecida"


def dia(iso: str) -> str:
    return dt.date.fromisoformat(iso).strftime("%d/%m/%Y")


def ano(t: float) -> str:
    try:
        return str(dt.datetime.fromtimestamp(t).year)
    except (OSError, OverflowError, ValueError):
        return "Sem data"


def falta(iso: str, hoje: dt.date) -> str:
    n = (dt.date.fromisoformat(iso) - hoje).days
    if n == 0:
        return "vence hoje"
    if n > 0:
        return "vence amanhã" if n == 1 else f"faltam {numero(n)} dias"
    return "venceu ontem" if n == -1 else f"venceu há {numero(-n)} dias"


def em_arquivos(n: int) -> str:
    return "em 1 arquivo" if n == 1 else f"em {numero(n)} arquivos"


_PLURAIS = {"Apresentação": "apresentações", "Procuração": "procurações", "Certidão": "certidões", "Declaração": "declarações",
            "Memorial descritivo": "memoriais descritivos", "Outro documento": "outros documentos"}


def especie(nome: str, n: int) -> str:
    return nome.lower() if n == 1 else _PLURAIS.get(nome, nome.lower() + "s")


def nome_arquivo(nome: str) -> str:
    return "Meus lugares (Google Earth)" if nome.lower() == "myplaces.kml" else nome


def numero_incompleto(tipo: str, n: int) -> str:
    if tipo == "talvez":
        return ("Se for um CPF (11 números) ou um CNPJ (14 números ou letras), digite o número inteiro. "
                "Pela metade, ele não é encontrado.")
    nome, certo = ("O CPF", "11 números") if tipo == "cpf" else ("O CNPJ", "14 números ou letras")
    foram = "foi digitado 1" if n == 1 else f"foram digitados {n}"
    return f"{nome} tem {certo}, e {foram}. Digite o número inteiro, com ou sem pontos, para encontrar."


def sugestao(texto: str, n: int) -> str:
    return f"{texto} (1 arquivo)" if n == 1 else f"{texto} ({numero(n)} arquivos)"


def encontrados(n: int, terminou=True) -> str:
    fim = "" if terminou else " até agora"
    if n == 0:
        return "Nenhum arquivo encontrado" + fim
    return ("1 arquivo encontrado" if n == 1 else f"{numero(n)} arquivos encontrados") + fim


# O Windows em português mostra estas pastas com outro nome.
_PASTAS = {
    "desktop": "Área de Trabalho", "documents": "Documentos", "downloads": "Downloads", "pictures": "Imagens",
    "videos": "Vídeos", "movies": "Vídeos", "music": "Músicas",
}


def lugar(pasta: str, discos: list[dict]) -> str:
    """Disco e pastas: "Dados (D:) › Contratos › 2024"."""
    def barras(p):
        return p.replace("\\", "/").rstrip("/") + "/"

    donos = [d for d in discos if barras(pasta).startswith(barras(d["raiz"]))]
    disco = max(donos, key=lambda d: len(d["raiz"]), default=None)
    resto = pasta[len(disco["raiz"]) :] if disco else pasta
    partes = [p for p in resto.replace("\\", "/").split("/") if p]
    if disco and partes[:1] == ["Users"]:
        partes[0] = "Usuários"
        i = 3 if len(partes) > 3 and partes[2].startswith("OneDrive") else 2
        if len(partes) > i:
            partes[i] = _PASTAS.get(partes[i].lower(), partes[i])
    return " › ".join(([disco["nome"]] if disco else []) + partes) + (" (não está conectado)" if disco and disco.get("fora") else "")


def onde_procura(a: dict) -> str:
    if a["pasta"]:
        incluidos = [e["nome"] for e in a.get("externos", []) if e["incluir"] and e["raiz"]]
        return f"Só nesta pasta: {lugar(a['pasta'], a['discos'])}" + (f". Também em: {', '.join(incluidos)}" if incluidos else "")
    nomes = [d["nome"] for d in a["discos"] if d.get("incluir", True) and not d.get("fora")]
    if not nomes:
        return ""
    return "Procura em: " + (nomes[0] if len(nomes) == 1 else f"{', '.join(nomes[:-1])} e {nomes[-1]}")


def lendo_agora(a: dict) -> str:
    if not a["onde"]:
        return ""
    espere = ". Espere terminar para retirar." if a["onde"].startswith("*") else ""
    return f"Agora em: {lugar(a['onde'], a['discos'])}{espere}"


def externo(e: dict) -> str:
    """Situação de um pen drive ou HD externo na lista."""
    ligado = "Conectado" if e["raiz"] else "Não está conectado"
    return f"{ligado}  ·  {na_busca(e['arquivos'])}" if e["incluir"] else f"{ligado}  ·  Fora da busca"


def trabalhando(a: dict) -> bool:
    return a["fase"] == "procurando" or (a["fase"] == "lendo" and a["pendentes"] + a["paginas_faltam"] > 0)


def so_escaneados(a: dict) -> bool:
    """Todos os arquivos já foram lidos e só faltam os escaneados e as fotos."""
    return a["fase"] == "lendo" and not a["pendentes"] and a["paginas_faltam"] > 0


def porcentagem(a: dict) -> int | None:
    """None enquanto ainda não se sabe quantos arquivos existem."""
    if a["fase"] != "lendo" or not a["total"]:
        return None
    if so_escaneados(a):
        return (a["paginas"] - a["paginas_faltam"]) * 100 // a["paginas"]
    return (a["total"] - a["pendentes"]) * 100 // a["total"]


def progresso(a: dict) -> str:
    total, faltam = a["total"], a["pendentes"]
    if a["fase"] == "procurando":
        return "Ainda procurando arquivos…" + (f" {numero(faltam)} para ler até agora." if faltam else "")
    if so_escaneados(a):
        prontas = numero(a["paginas"] - a["paginas_faltam"])
        return f"Lendo os documentos escaneados e as fotos: {prontas} de {numero(a['paginas'])} ({porcentagem(a)}%). O resto já está pronto."
    return f"Ainda lendo os arquivos: {numero(total - faltam)} de {numero(total)} ({porcentagem(a)}%)"


def concluido(a: dict) -> str:
    return f"Pronto! A leitura terminou. {na_busca(a['total'])}."


def na_busca(n: int) -> str:
    return "1 arquivo na busca" if n == 1 else f"{numero(n)} arquivos na busca"


def rodape(a: dict) -> str:
    if a["fase"] == "pasta_inacessivel":
        return "A pasta escolhida não está disponível agora. Os resultados antigos continuam aqui."
    if trabalhando(a):
        return "Você já pode buscar enquanto isso."
    return f"{na_busca(a['total'])}."


def _instante(d: dt.date) -> float:
    return dt.datetime.combine(d, dt.time()).timestamp()


def periodo(escolha: str, hoje: dt.date, ano=None, de=None, ate=None) -> tuple[float | None, float | None]:
    """Início (incluído) e fim (não incluído) do período."""
    dia = dt.timedelta(days=1)
    if escolha == "30dias":
        return _instante(hoje - 30 * dia), None
    if escolha == "este_ano":
        ano = hoje.year
    if escolha in ("este_ano", "ano"):
        return _instante(dt.date(ano, 1, 1)), _instante(dt.date(ano + 1, 1, 1))
    if escolha == "intervalo":
        if de > ate:
            de, ate = ate, de
        return _instante(de), _instante(ate + dia)
    return None, None
