"""Interpreta o que foi digitado e monta a pergunta para o índice."""

import re
from dataclasses import dataclass, field

from .normalizar import (
    PREFIXO_MATRICULA,
    PREFIXO_SEM_DDD,
    PREFIXO_TELEFONE,
    ROTULOS_MATRICULA,
    cpf_valido,
    dobrar,
    eh_numero_curto,
    limpar,
    separar,
    telefones,
)

_LIGACOES = frozenset({"de", "da", "do", "das", "dos", "e"})
_ROTULOS_DOC = frozenset({"cpf", "cnpj", "cgc"})
_ROTULOS_FONE = frozenset({"telefone", "tel", "fone", "celular", "cel", "whatsapp"})
_ASPAS = str.maketrans({"“": '"', "”": '"', "„": '"', "«": '"', "»": '"'})


@dataclass(frozen=True)
class Parte:
    termos: tuple[str, ...]
    comeco: bool  # aceita palavra incompleta
    telefone: tuple[str, str] | None = None  # (DDD ou vazio, número)
    soltas: tuple["Parte", ...] = ()  # "5000 6000" pode ser telefone ou duas matrículas

    @property
    def numero(self) -> bool:
        return self.termos[0][0].isdigit()

    def fts(self, inteira=False) -> str:
        frase = '"' + " ".join(self.termos) + '"'
        if self.telefone:
            ddd, numero = self.telefone
            itens = [frase, f'"{numero}"', f'"{PREFIXO_TELEFONE}{ddd}{numero}"']
            if ddd:  # quem anotou sem DDD também vale; com outro DDD, não
                itens.append(f'"{PREFIXO_SEM_DDD}{numero}"')
            if self.soltas:
                itens.append("(" + " AND ".join(p.fts() for p in self.soltas) + ")")
            return "(" + " OR ".join(itens) + ")"
        return frase + (" *" if self.comeco and not inteira else "")


@dataclass
class Consulta:
    partes: list[Parte] = field(default_factory=list)
    rotulo_matricula: bool = False

    @property
    def vazia(self) -> bool:
        return not self.partes

    def todas(self) -> str:
        itens = [p.fts() for p in self.partes]
        if self.rotulo_matricula:
            itens.append('("matricula" * OR "matr" OR "mat")')
        return " AND ".join(itens)

    def juntas(self) -> list[str]:
        """Perguntas da mais exigente para a menos: lado a lado, depois próximas."""
        nomes = [p for p in self.partes if not p.numero]
        if len(nomes) < 2:
            return []
        n = len(nomes)
        colados = " ".join(p.fts(inteira=True) for p in nomes)
        perto = " ".join(p.fts() for p in nomes)
        return [f"NEAR({colados}, {2 * n - 3})", f"NEAR({perto}, {2 * n})"]

    def para(self, texto_dobrado: str) -> "Consulta":
        """Neste texto, "5000 6000" é um telefone ou são dois números separados?"""
        if not any(p.soltas for p in self.partes):
            return self
        achados = {t.numero for t in telefones(texto_dobrado)}
        partes = []
        for p in self.partes:
            partes += p.soltas if p.soltas and p.telefone[1] not in achados else (p,)
        return Consulta(partes, self.rotulo_matricula)

    def matricula(self) -> str | None:
        partes = [s for p in self.partes for s in (p.soltas or (p,))]
        curtos = [p.termos[0] for p in partes if len(p.termos) == 1 and eh_numero_curto(p.termos[0])]
        if not curtos:
            return None
        return " OR ".join(f'"{PREFIXO_MATRICULA}{n}"' for n in curtos)


def interpretar(digitado: str) -> Consulta:
    texto = dobrar(limpar(digitado.translate(_ASPAS)))
    c = Consulta()
    soltos: list[Parte] = []
    for i, pedaco in enumerate(texto.split('"')):
        termos, _ = separar(pedaco)
        if not termos:
            continue
        if i % 2:  # entre aspas
            c.partes.append(Parte(tuple(t.texto for t in termos), False))
            continue
        for f in _telefones(pedaco, termos):
            dentro = [t for t in termos if f.inicio <= t.inicio < f.fim]
            soltos.append(_parte_telefone(pedaco, f, dentro))
            termos = [t for t in termos if t not in dentro]
        if not termos:
            continue
        # Números ligados por pontuação ficam em ordem: 12/03/2024, 12.345/2020.
        grupo = [termos[0]]
        for t in termos[1:]:
            meio = pedaco[grupo[-1].fim : t.inicio]
            if t.texto.isdigit() and grupo[-1].texto.isdigit() and re.fullmatch(r"[-/.:,]", meio):
                grupo.append(t)
            else:
                soltos.append(_parte(grupo))
                grupo = [t]
        soltos.append(_parte(grupo))

    tem_numero = any(p.numero for p in soltos)
    tem_curto = any(len(p.termos) == 1 and eh_numero_curto(p.termos[0]) for p in soltos)
    tem_doc = any(len(p.termos[0]) in (11, 14) and p.termos[0][-2:].isdigit() for p in soltos)
    uteis = [p for p in soltos if p.termos[0] not in _LIGACOES]
    if tem_doc:
        uteis = [p for p in uteis if p.termos[0] not in _ROTULOS_DOC]
    if any(p.telefone for p in uteis):
        uteis = [p for p in uteis if p.termos[0] not in _ROTULOS_FONE]
    if tem_numero and tem_curto and any(p.termos[0] in ROTULOS_MATRICULA for p in uteis):
        uteis = [p for p in uteis if p.termos[0] not in ROTULOS_MATRICULA]
        c.rotulo_matricula = True
    if not uteis and not c.partes:
        uteis = soltos
    for p in uteis:
        if p not in c.partes:
            c.partes.append(p)
    return c


def _telefones(pedaco, termos):
    if any(t.texto in ROTULOS_MATRICULA or t.texto in _ROTULOS_DOC for t in termos):
        return []  # a pessoa já disse que o número é outra coisa
    cpfs = {t.inicio for t in termos if t.texto[0] == "0" and cpf_valido(t.texto)}  # "012..." não é 0 + DDD
    return [
        f for f in telefones(pedaco) if f.inicio not in cpfs
        and all(f.inicio <= t.inicio and t.fim <= f.fim for t in termos if t.inicio < f.fim and t.fim > f.inicio)
    ]


def _parte_telefone(pedaco, f, dentro) -> Parte:
    certo = len(dentro) == 1 or (f.ddd and len(f.numero) == 9) or f.numero[0] == "0" or re.search(r"[^0-9 ]", pedaco[f.inicio : f.fim])
    soltas = () if certo else tuple(_parte([t]) for t in dentro)
    return Parte(tuple(t.texto for t in dentro), False, (f.ddd, f.numero), soltas)


def _parte(grupo) -> Parte:
    termos = tuple(t.texto for t in grupo)
    return Parte(termos, not termos[0][0].isdigit())


_DEPOIS_DO_ROTULO = re.compile(r"(?<![0-9a-z])(cpf|cnpj|cgc)[ :.]*(?:(?:n|no|nr|numero)[ :.]+)?(?=[0-9a-z])")
_NUMERO_CPF = re.compile(r"\d+(?:[ ./-]+\d+)*")
_NUMERO_CNPJ = re.compile(r"[0-9a-z]+(?:[./-]+[0-9a-z]+)*")
_PEDACO_CPF = re.compile(r"(?<![0-9a-z.,/-])\d{3}\.\d{3}\.\d{3}(?:-\d?)?(?![0-9a-z.,/-])")
_PEDACO_CNPJ = re.compile(r"(?<![0-9a-z.,/-])[0-9a-z]{2}\.[0-9a-z]{3}\.[0-9a-z]{3}/(?:[0-9a-z]{1,4}(?:-\d?)?)?(?![0-9a-z.,/-])")


def incompleto(digitado: str) -> tuple[str, int] | None:
    """O CPF ou CNPJ foi digitado pela metade?

    Devolve ("cpf" ou "cnpj", quantos algarismos) quando é certo, ou ("talvez", quantos)
    quando é só um número comprido que não tem o tamanho de nenhum dos dois.
    """
    # O que está entre aspas é procurado como foi escrito.
    texto = " ".join(dobrar(limpar(digitado.translate(_ASPAS))).split('"')[::2])
    termos = [t.texto for t in separar(texto)[0]]
    if any((len(t) == 11 and t.isdigit()) or (len(t) == 14 and t[-2:].isdigit()) for t in termos):
        return None

    def contar(s):
        return sum(c.isalnum() for c in s)

    if m := _DEPOIS_DO_ROTULO.search(texto):
        tipo = "cpf" if m[1] == "cpf" else "cnpj"
        achados = [x[0] for p in (_NUMERO_CPF, _NUMERO_CNPJ)[: 1 if tipo == "cpf" else 2] if (x := p.match(texto, m.end()))]
        achados = [a for a in achados if any(c.isdigit() for c in a)]
        return (tipo, max(map(contar, achados))) if achados else None
    if m := _PEDACO_CNPJ.search(texto):
        return "cnpj", contar(m[0])
    if m := _PEDACO_CPF.search(texto):
        return "cpf", contar(m[0])
    if any(t in ROTULOS_MATRICULA or t in _ROTULOS_FONE for t in termos):
        return None
    compridos = [len(t) for t in termos if t.isdigit() and 6 <= len(t) <= 13]
    return ("talvez", max(compridos)) if compridos else None
