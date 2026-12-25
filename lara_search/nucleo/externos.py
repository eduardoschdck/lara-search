"""Pen drives e HDs externos.

A letra muda de um dia para o outro. Por isso, no índice o caminho começa com "*" e a identificação do
pen drive ("*1A2B3C4D-7680/Contratos/a.docx"). O asterisco não pode existir em caminhos do Windows.
Só vira caminho de verdade na hora de abrir, se o pen drive estiver ligado.
"""

import os
import time

from ..plataforma import externos as _procurar
from ..plataforma import sinal_discos
from . import indice

MARCA = "*"
_CONFERIR = 2.0  # segundos entre uma olhada e outra


def raiz(id_: str) -> str:
    return MARCA + id_


def dono(caminho: str) -> str | None:
    """Identificação do pen drive, ou None se o arquivo é do computador."""
    return caminho[1:].split(os.sep, 1)[0] if caminho.startswith(MARCA) else None


def real(caminho: str, ligados: dict[str, str]) -> str | None:
    """O caminho para abrir. None se o pen drive não está ligado. "ligados" é {identificação: onde está}."""
    id_ = dono(caminho)
    if id_ is None:
        return caminho
    if id_ not in ligados:
        return None
    return os.path.join(ligados[id_], caminho[len(raiz(id_)) + 1 :])


def mesma_data(antes: float, agora: float, fat: bool) -> bool:
    """No formato FAT, a hora gravada muda com o fuso do computador, sempre em horas cheias."""
    if antes == agora:
        return True
    dif = abs(antes - agora)
    return fat and dif <= 26 * 3600 and min(dif % 3600, 3600 - dif % 3600) <= 2


class Externos:
    """Lado do indexador: quem está ligado, o que a pessoa respondeu e o que falta conferir."""

    def __init__(self, con):
        self._con = con
        self.ligados: dict[str, dict] = {}
        self.conhecidos: dict[str, dict] = {d["id"]: d for d in indice.ler_config(con, "externos", [])}
        self.a_conferir: set[str] = set()
        self.novidade = False
        self._sinal, self._quando, self._de_novo = None, -100.0, None

    # ---------- quem está ligado ----------

    def atualizar(self) -> bool:
        """Pergunta ao sistema agora. Devolve True se algo mudou."""
        agora: dict[str, dict] = {}
        for d in _procurar():
            agora.setdefault(d["id"], d)  # cópias idênticas de um pen drive: vale a primeira
        mudou = {i: d["raiz"] for i, d in agora.items()} != {i: d["raiz"] for i, d in self.ligados.items()}
        self.a_conferir |= {i for i in agora if self.incluido(i) and agora[i]["raiz"] != self.ligados.get(i, {}).get("raiz")}
        self.ligados = agora
        self.a_conferir &= set(agora)
        self.novidade |= mudou
        return mudou

    def vigiar(self) -> bool:
        """Chamado o tempo todo: só pergunta de verdade quando a lista de discos muda."""
        agora = time.monotonic()
        if agora - self._quando >= _CONFERIR:
            self._quando = agora
            sinal = sinal_discos()
            if sinal != self._sinal:
                self._sinal, self._de_novo = sinal, agora + 3  # às vezes ele aparece antes de estar pronto
                self.atualizar()
            elif self._de_novo and agora >= self._de_novo:
                self._de_novo = None
                self.atualizar()
        return self.novidade

    def ligado(self, caminho: str) -> bool:
        """Confere na hora se ainda dá para ler deste pen drive."""
        id_ = dono(caminho)
        return id_ is None or (id_ in self.ligados and os.path.isdir(self.ligados[id_]["raiz"]))

    # ---------- caminhos ----------

    def real(self, caminho: str) -> str | None:
        return real(caminho, {i: d["raiz"] for i, d in self.ligados.items()})

    def guardar(self, caminho: str) -> str:
        """O contrário de real(): como o caminho fica no índice."""
        for i, d in self.ligados.items():
            base = os.path.join(d["raiz"], "")
            if os.path.join(caminho, "").startswith(base):
                resto = caminho[len(base) :]
                return raiz(i) + (os.sep + resto if resto else "")
        return caminho

    def fat(self, caminho: str) -> bool:
        return bool(self.ligados.get(dono(caminho), {}).get("fat"))

    def adotar(self, lugar: str) -> str:
        """A pasta escolhida em versões antigas podia estar em um pen drive, guardada com a letra."""
        novo = self.guardar(lugar)
        if novo != lugar:
            n = len(lugar) + 1
            cond, args = indice.dentro_de([lugar])
            self._con.execute(
                f"UPDATE OR IGNORE arquivos SET caminho = ? || substr(caminho, {n}), pasta = ? || substr(pasta, {n}) WHERE {cond}",
                (novo, novo, *args))
            indice.gravar_config(self._con, "lugar", novo)
        return novo

    # ---------- o que a pessoa escolheu ----------

    def incluido(self, id_: str) -> bool:
        return bool(self.conhecidos.get(id_, {}).get("incluir"))

    def responder(self, id_: str, incluir: bool, nome: str):
        self.conhecidos[id_] = {"id": id_, "nome": nome, "incluir": incluir}
        indice.gravar_config(self._con, "externos", list(self.conhecidos.values()))
        if incluir:
            self.a_conferir |= {id_} & set(self.ligados)
        else:
            self.a_conferir.discard(id_)
            indice.esquecer(self._con, raiz(id_))

    def raizes(self, ids=None) -> list[str]:
        """Onde estão os incluídos que estão ligados."""
        return [d["raiz"] for i, d in self.ligados.items() if self.incluido(i) and (ids is None or i in ids)]

    def fora(self) -> list[str]:
        """Os incluídos que não estão ligados: o que é deles fica no índice, à espera."""
        return [raiz(i) for i in self.conhecidos if self.incluido(i) and i not in self.ligados]

    def estado(self) -> list[dict]:
        """Para a tela. "incluir" é None enquanto a pessoa não respondeu."""
        saida = []
        for i in {**self.conhecidos, **self.ligados}:
            conhecido, ligado = self.conhecidos.get(i), self.ligados.get(i)
            if not ligado and not (conhecido and conhecido["incluir"]):
                continue
            cond, args = indice.dentro_de([raiz(i)])
            n = self._con.execute(f"SELECT count(*) FROM arquivos WHERE {cond}", args).fetchone()[0]
            saida.append({
                "id": i, "nome": (conhecido or ligado)["nome"], "incluir": conhecido["incluir"] if conhecido else None,
                "raiz": ligado["raiz"] if ligado else None, "arquivos": n,
            })
        return saida


def como_discos(estado: list[dict]) -> list[dict]:
    """Para a tela dizer onde está cada arquivo."""
    return [{"id": e["id"], "raiz": raiz(e["id"]), "nome": e["nome"], "fora": e["raiz"] is None, "incluir": e["incluir"]} for e in estado]
