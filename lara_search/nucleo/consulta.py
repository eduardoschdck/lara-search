"""Interpreta o que foi digitado e monta a pergunta para o índice."""

import re
from dataclasses import dataclass, field

from .normalizar import (
    PREFIXO_MATRICULA,
    ROTULOS_MATRICULA,
    dobrar,
    eh_numero_curto,
    limpar,
    separar,
)

_LIGACOES = frozenset({"de", "da", "do", "das", "dos", "e"})
_ROTULOS_DOC = frozenset({"cpf", "cnpj", "cgc"})
_ASPAS = str.maketrans({"“": '"', "”": '"', "„": '"', "«": '"', "»": '"'})


@dataclass(frozen=True)
class Parte:
    termos: tuple[str, ...]
    comeco: bool  # aceita palavra incompleta

    @property
    def numero(self) -> bool:
        return self.termos[0][0].isdigit()

    def fts(self, inteira=False) -> str:
        frase = '"' + " ".join(self.termos) + '"'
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

    def matricula(self) -> str | None:
        curtos = [p.termos[0] for p in self.partes if len(p.termos) == 1 and eh_numero_curto(p.termos[0])]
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
    if tem_numero and tem_curto and any(p.termos[0] in ROTULOS_MATRICULA for p in uteis):
        uteis = [p for p in uteis if p.termos[0] not in ROTULOS_MATRICULA]
        c.rotulo_matricula = True
    if not uteis and not c.partes:
        uteis = soltos
    for p in uteis:
        if p not in c.partes:
            c.partes.append(p)
    return c


def _parte(grupo) -> Parte:
    termos = tuple(t.texto for t in grupo)
    return Parte(termos, not termos[0][0].isdigit())
