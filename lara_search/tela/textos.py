"""Frases mostradas na tela e cálculo dos períodos de data."""

import datetime as dt

MOTIVOS = {
    "senha": "Protegido por senha",
    "corrompido": "Arquivo danificado ou em formato desconhecido",
    "vazio": "Arquivo vazio",
    "em_uso": "Aberto em outro programa ou sem permissão de leitura",
    "sumiu": "Não foi encontrado na hora da leitura",
    "grande": "Grande demais para ser lido",
    "tempo": "Demorou demais para ser lido",
    "travou": "Causou uma falha durante a leitura",
}
TIPOS = {"word": "Word", "excel": "Excel", "pdf": "PDF", "mapa": "Mapas"}


def numero(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def data(t: float) -> str:
    try:
        return dt.datetime.fromtimestamp(t).strftime("%d/%m/%Y")
    except (OSError, OverflowError, ValueError):
        return "desconhecida"


def encontrados(n: int) -> str:
    if n == 0:
        return "Nenhum arquivo encontrado"
    return "1 arquivo encontrado" if n == 1 else f"{numero(n)} arquivos encontrados"


def andamento(a: dict) -> str:
    fase, total, faltam = a["fase"], a["total"], a["pendentes"]
    if fase == "sem_pasta":
        return "Escolha a pasta em que o Lara Search vai procurar."
    if fase == "pasta_inacessivel":
        return "A pasta escolhida não está disponível agora. Os resultados antigos continuam aqui."
    if fase == "procurando":
        return "Procurando arquivos novos… Você já pode buscar."
    if fase == "lendo" and faltam:
        return f"Lendo arquivos: {numero(total - faltam)} de {numero(total)}. Você já pode buscar."
    return f"Tudo pronto: {numero(total)} arquivos na busca."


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
