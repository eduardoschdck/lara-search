"""Processo de segundo plano: procura arquivos, manda ler e grava no índice.

É o único que grava no banco. A fila é a coluna "pendente", então ele retoma
de onde parou depois de desligar.
"""

import multiprocessing as mp
import os
import time
from collections import deque
from itertools import islice
from multiprocessing.connection import wait
from pathlib import Path

from ..plataforma import discos, meus_lugares, na_bateria, pastas_ignoradas, so_na_nuvem
from . import indice, registro
from .documento import VERSAO_LEITOR
from .externos import Externos, como_discos, mesma_data
from .leitor import Leitor

LEITORES = max(1, min(4, (os.cpu_count() or 2) // 2))
INTERVALO = 0.7  # segundos entre um aviso e outro para a tela
REPETIR = 300.0  # segundos até tentar de novo os arquivos em uso; dobra a cada vez
REPETIR_MAX = 3600.0
CONFERIR_MIN, CONFERIR_MAX = 300.0, 7200.0  # segundos entre uma conferência automática e outra
POUCAS = 50  # até tantas mudanças, a conferência automática não mostra barra de progresso


def intervalo(duracao: float, bateria: bool) -> float:
    """Conferir ocupa no máximo uns 5% do tempo, e bem menos na bateria."""
    return min(CONFERIR_MAX, max(CONFERIR_MIN, 20 * duracao) * (4 if bateria else 1))


class _Energia:
    """Pergunta ao sistema no máximo a cada 15 segundos."""

    def __init__(self):
        self._quando, self._bateria = -100.0, False

    def __call__(self) -> bool:
        if time.monotonic() - self._quando > 15:
            self._quando, self._bateria = time.monotonic(), na_bateria()
        return self._bateria


def _listar(raizes: list[str], falhas: list[str], ignoradas, entrar):
    """Percorre as pastas sem seguir atalhos. As sem acesso vão para "falhas".

    "entrar" é chamada a cada pasta e devolve False para parar.
    """
    caminhos, nomes = ignoradas
    pilha = list(reversed(raizes))
    while pilha:
        pasta = pilha.pop()
        if not entrar(pasta):
            return
        try:
            with os.scandir(pasta) as itens:
                for item in itens:
                    if item.name.startswith((".", "~$")):
                        continue
                    if item.is_dir(follow_symlinks=False):
                        if not (
                            item.name.lower().endswith(".photoslibrary")  # biblioteca do programa Fotos, no Mac
                            or                             item.is_junction()
                            or item.name.lower() in nomes
                            or os.path.normcase(item.path) in caminhos
                        ):
                            pilha.append(item.path)
                    elif item.name.lower() in nomes:
                        continue
                    elif (tipo := indice.TIPOS.get(os.path.splitext(item.name)[1].lower())) and item.is_file(
                        follow_symlinks=False
                    ):
                        try:
                            yield item, tipo, item.stat(follow_symlinks=False)
                        except OSError:
                            falhas.append(item.path)
        except OSError:
            falhas.append(pasta)


def varrer(con, raizes: list[str], deve_parar=lambda: False, avisar=lambda onde: None, ignoradas=((), ()), ausentes=(), repetir=True, ext=None, so=None) -> bool:
    """Compara os discos com o índice e marca só o que mudou. Devolve False se não terminou.

    "ausentes" são discos já conhecidos que não estão ligados agora: o que é deles fica no índice.
    Com "repetir" falso, os arquivos em uso esperam a vez deles em repetir_temporarios().
    "ext" traduz os caminhos dos pen drives. Com "so" (pastas como estão no índice), o resto nem é olhado.
    """
    guardar = ext.guardar if ext else lambda c: c
    falhas = [r for r in raizes if not os.path.isdir(r)]
    if len(falhas) == len(raizes):
        return False  # tudo fora do ar: não apaga nada do índice
    boas = [r for r in raizes if r not in falhas]
    cond, args = indice.dentro_de(so) if so is not None else ("1", [])
    conhecidos = {
        r[0]: r[1:]
        for r in con.execute("SELECT caminho, id, tamanho, modificado, versao_leitor, motivo, pendente FROM arquivos WHERE " + cond, args)
    }
    vistos = set()
    parou = False
    ultimo = 0.0

    def entrar(pasta):
        nonlocal parou, ultimo
        if time.monotonic() - ultimo > INTERVALO:
            con.commit()
            avisar(guardar(pasta))
            parou = deve_parar()
            ultimo = time.monotonic()
        return not parou

    for item, tipo, st in _listar(boas, falhas, ignoradas, entrar):
        caminho = guardar(item.path)
        if caminho in vistos:
            continue
        vistos.add(caminho)
        criado = getattr(st, "st_birthtime", st.st_mtime)
        antigo = conhecidos.get(caminho)
        if antigo is None:
            novo = con.execute(
                """INSERT INTO arquivos (caminho, nome, pasta, tipo, tamanho, modificado, criado, criado_sistema)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (caminho, item.name, os.path.dirname(caminho), tipo, st.st_size, st.st_mtime, criado, criado),
            )
            if tipo == "foto":
                indice.foto_na_fila(con, novo.lastrowid)
            else:
                indice.gravar_nome(con, novo.lastrowid, item.name)
            continue
        id_, tamanho, modificado, versao, motivo, pendente = antigo
        mudou = tamanho != st.st_size or not mesma_data(modificado, st.st_mtime, bool(ext and ext.fat(caminho)))
        if not mudou and modificado != st.st_mtime:  # só o fuso mudou
            con.execute("UPDATE arquivos SET modificado = ? WHERE id = ?", (st.st_mtime, id_))
        # Quem está só na nuvem não é relido à toa: perderia o texto que já foi guardado.
        reler = not so_na_nuvem(st) and (versao != VERSAO_LEITOR or (repetir and motivo in indice.TEMPORARIOS))
        if mudou or (not pendente and reler):
            _por_na_fila(con, id_, st, mudou, tipo)
    # Se um pen drive saiu no meio, pastas inteiras podem ter parecido vazias: começa de novo depois.
    if parou or (ext and ext.atualizar()):
        con.commit()
        return False
    falhas = [guardar(f) for f in falhas] + list(ausentes)
    # Sumiu do disco: sai do índice, a não ser que a pasta dele não tenha podido ser lida.
    protegidos = tuple(os.path.join(f, "") for f in falhas)
    apagados = [
        v[0]
        for c, v in conhecidos.items()
        if c not in vistos and c not in falhas and not (protegidos and c.startswith(protegidos))
    ]
    indice.apagar(con, apagados)
    con.commit()
    return True


def _por_na_fila(con, id_, st, mudou: bool, tipo: str):
    if tipo == "foto":
        con.execute(
            "UPDATE arquivos SET tamanho = ?, modificado = ?, criado_sistema = ? WHERE id = ?",
            (st.st_size, st.st_mtime, getattr(st, "st_birthtime", st.st_mtime), id_))
        indice.foto_na_fila(con, id_, mudou)
        return
    if mudou:
        # As páginas podem ser outras. O texto já guardado continua valendo até a próxima leitura.
        con.execute("DELETE FROM ocr WHERE id = ?", (id_,))
    con.execute(
        "UPDATE arquivos SET pendente = 1, tamanho = ?, modificado = ?, criado_sistema = ? WHERE id = ?",
        (st.st_size, st.st_mtime, getattr(st, "st_birthtime", st.st_mtime), id_),
    )


def repetir_temporarios(con, ext=None) -> int:
    """Põe de volta na fila o que estava em uso, fora do lugar ou na nuvem. Devolve quantos."""
    linhas = con.execute(
        f"""SELECT id, caminho, tamanho, modificado, tipo FROM arquivos
            WHERE NOT pendente AND motivo IN ({','.join('?' * len(indice.TEMPORARIOS))})""", indice.TEMPORARIOS
    ).fetchall()
    n = 0
    for id_, caminho, tamanho, modificado, tipo in linhas:
        if ext and (caminho := ext.real(caminho)) is None:
            continue
        try:
            st = os.stat(caminho, follow_symlinks=False)
        except OSError:
            continue
        if not so_na_nuvem(st):
            _por_na_fila(con, id_, st, (tamanho, modificado) != (st.st_size, st.st_mtime), tipo)
            n += 1
    con.commit()
    return n


def _proximas(con, em_curso: set, pulados: set, fora=()) -> list[tuple]:
    """Tarefas (modo, id, página), dos arquivos mais recentes para os mais antigos.

    As páginas escaneadas só entram quando não falta mais nenhum arquivo, e as fotos ficam por último.
    """
    lidos = {t[1] for t in em_curso if t[0] == "ler"}
    cond, args = indice.dentro_de(fora)  # pen drives desligados esperam
    linhas = con.execute(
        f"SELECT id FROM arquivos WHERE pendente = 1 AND NOT ({cond}) ORDER BY modificado DESC LIMIT ?",
        (*args, 200 + len(lidos) + len(pulados)),
    ).fetchall()
    if linhas := [r for r in linhas if r[0] not in pulados]:
        return [("ler", r[0], 0) for r in linhas if r[0] not in lidos]
    linhas = con.execute(
        f"""SELECT o.id, o.pagina FROM ocr o JOIN arquivos a ON a.id = o.id WHERE o.texto IS NULL AND NOT ({cond})
            ORDER BY a.tipo = 'foto', a.modificado DESC, o.id, o.pagina""", args
    )
    tarefas = (("ocr", id_, pagina) for id_, pagina in linhas if id_ not in pulados)
    return list(islice((t for t in tarefas if t not in em_curso), 40))


def processar(con, leitores, deve_parar=lambda: False, avisar=lambda onde: None, bateria=lambda: False, ext=None):
    """Lê tudo que está pendente e depois as páginas escaneadas. Na bateria, um arquivo por vez."""
    fila: deque = deque()
    pulados: set[int] = set()  # escaneados fora do ar agora: ficam para a próxima vez
    ultimo, onde = 0.0, ""
    while True:
        if deve_parar():
            break
        ocupados = [l for l in leitores if l.tarefa]
        if not fila:
            fila.extend(_proximas(con, {l.tarefa for l in ocupados}, pulados, ext.fora() if ext else ()))
            if not fila and not ocupados:
                break
        for l in leitores[:1] if bateria() else leitores:
            while not l.tarefa and fila:
                modo, id_, pagina = fila.popleft()
                r = con.execute("SELECT caminho FROM arquivos WHERE id = ?", (id_,)).fetchone()
                if r is None or id_ in pulados:
                    continue
                caminho = ext.real(r["caminho"]) if ext else r["caminho"]
                if caminho is None:
                    pulados.add(id_)
                    continue
                extra = pagina if modo == "ocr" else indice.paginas_lidas(con, id_)
                l.pedir((modo, id_, pagina), (modo, caminho, extra))
                onde = os.path.dirname(r["caminho"])
        wait([l.canal for l in leitores if l.tarefa], timeout=0.5)
        for l in leitores:
            if not l.tarefa:
                continue
            modo, id_, pagina = l.tarefa
            resposta = l.receber()
            if resposta is None:
                continue
            r = con.execute("SELECT nome, caminho, tipo FROM arquivos WHERE id = ?", (id_,)).fetchone()
            if r is None:
                continue  # saiu do índice enquanto era lido
            leu, dados = resposta[0] == "ok", resposta[1]
            if not leu and ext and not ext.ligado(r["caminho"]):
                pulados.add(id_)  # retiraram o pen drive: não é defeito do arquivo, e ele continua na fila
                continue
            if not leu:
                registro.anotar("nao_lido", f"arquivo={id_} motivo={dados}" + (f" pagina={pagina}" if pagina else ""))
            if r["tipo"] == "foto" and not (leu and modo == "ler"):
                if dados in indice.TEMPORARIOS and not leu:
                    indice.adiar_foto(con, id_, dados)
                else:
                    indice.gravar_foto(con, id_, dados if leu else "")
            elif modo == "ocr":
                if leu or dados not in indice.TEMPORARIOS:
                    indice.gravar_pagina(con, id_, pagina, dados if leu else "")
                else:
                    pulados.add(id_)
            elif leu:
                indice.gravar_leitura(con, id_, r["nome"], dados)
            else:
                indice.gravar_erro(con, id_, r["nome"], dados)
        if time.monotonic() - ultimo > INTERVALO:
            con.commit()
            avisar(onde)
            ultimo = time.monotonic()
    con.commit()


def _conferir_discos(con) -> tuple[list[dict], list[str]]:
    """Discos ligados agora e raízes dos que já entraram no índice e não estão ligados."""
    ligados = discos()
    conhecidos = {d["id"]: d for d in indice.ler_config(con, "discos", [])}
    agora = {d["id"]: d for d in ligados}
    raizes = {d["raiz"] for d in ligados}
    ausentes = [d["raiz"] for i, d in conhecidos.items() if i not in agora and d["raiz"] not in raizes]
    indice.gravar_config(con, "discos", list((conhecidos | agora).values()))
    return ligados, ausentes


def _rodar(pasta_dados: str, canal, so_pasta: str | None):
    from ..plataforma import baixa_prioridade

    registro.configurar(Path(pasta_dados))
    try:
        baixa_prioridade()
    except OSError:
        pass
    pai = mp.parent_process()
    con = indice.abrir(Path(pasta_dados) / "indice.db")
    ordens: deque = deque()
    ext = Externos(con)

    def ha_ordem():
        try:
            while canal.poll():
                ordens.append(canal.recv())
        except (EOFError, OSError):
            ordens.append(("sair",))
        if not pai.is_alive():
            ordens.append(("sair",))
        if ext.vigiar():
            ext.novidade = False
            ordens.append(("ligou",))
        return bool(ordens)

    ligados: list[dict] = []

    def avisar(fase, onde=""):
        lugar = indice.ler_config(con, "lugar")
        externos = ext.estado()
        try:
            canal.send({"fase": fase, "pasta": lugar, "onde": onde, "discos": ligados + como_discos(externos), "externos": externos,
                        **indice.resumo(con, ext.fora())})
        except OSError:
            pass

    leitores: list[Leitor] = []
    energia = _Energia()

    def ler_tudo(aviso):
        while len(leitores) < LEITORES:
            leitores.append(Leitor())
        processar(con, leitores, ha_ordem_ou_hora, aviso, energia, ext)

    def ha_ordem_ou_hora():
        # Muitas fotos podem levar horas. Os arquivos novos não esperam por elas.
        if not ha_ordem() and completo and time.monotonic() - conferiu >= max(CONFERIR_MIN, intervalo(duracao, energia())):
            ordens.append(("conferir",))
        return bool(ordens)

    def nada(onde):
        pass

    ordens.append(("lugar", so_pasta) if so_pasta else ("atualizar",))
    pronto, duracao, conferiu = False, 0.0, time.monotonic()
    andando = False  # a tela está mostrando uma leitura que ainda não terminou
    completo = False  # já percorreu tudo ao menos uma vez
    ext.vigiar()
    ext.novidade = False
    espera, desde = REPETIR, time.monotonic()
    try:
        while True:
            terminou = time.monotonic()
            while not ha_ordem():
                canal.poll(2)
                if pronto and time.monotonic() - desde >= espera:
                    # Sem barra de progresso: são poucos arquivos, e a pessoa não pediu nada.
                    if repetir_temporarios(con, ext):
                        ler_tudo(nada)
                        if not ordens:
                            avisar("pronto")
                    espera, desde = min(espera * 2, REPETIR_MAX), time.monotonic()
                if pronto and time.monotonic() - terminou >= intervalo(duracao, energia()):
                    ordens.append(("conferir",))
            pronto = False
            ordem = ordens.popleft()
            # Só o pen drive que chegou, sem percorrer o computador de novo.
            so_externos = completo and ordem[0] in ("ligou", "externo")
            # Ninguém pediu: trabalha sem chamar a atenção.
            sozinho = ordem[0] == "conferir" or (so_externos and ordem[0] == "ligou")
            if not sozinho:
                espera, desde = REPETIR, time.monotonic()
            if ordem[0] == "sair":
                return
            if ordem[0] == "lugar":
                indice.gravar_config(con, "lugar", ordem[1])
            if ordem[0] == "externo":
                ext.responder(*ordem[1:])
            if so_externos:
                alvos = set(ext.a_conferir)
                raizes, ausentes, so = ext.raizes(alvos), [], [ext.guardar(r) for r in ext.raizes(alvos)]
                if ordem[0] == "externo" and raizes:
                    avisar("procurando")
                else:
                    r = indice.resumo(con, ext.fora())
                    avisar("lendo" if r["pendentes"] + r["paginas_faltam"] else "pronto")
                ignoradas = pastas_ignoradas(raizes)
            else:
                completo = False
                ext.atualizar()
                ext.novidade = False
                alvos, so = set(ext.a_conferir), None
                lugar = indice.ler_config(con, "lugar")  # None: o computador inteiro
                ligados, ausentes = _conferir_discos(con)
                if lugar:
                    lugar = ext.adotar(lugar)
                if not sozinho:
                    avisar("procurando")
                raizes = [d["raiz"] for d in ligados]
                if lugar:
                    onde = ext.real(lugar)
                    raizes, ausentes = [onde] if onde else [], [] if onde else [lugar]
                else:
                    raizes += meus_lugares()  # fica dentro de uma pasta que não é percorrida
                raizes += ext.raizes()
                ausentes = ausentes + ext.fora()
                ignoradas = pastas_ignoradas([d["raiz"] for d in ligados] + ext.raizes())
            inicio = time.monotonic()
            if (raizes or not so_externos) and not varrer(
                con, raizes, ha_ordem, nada if sozinho else lambda onde: avisar("procurando", onde), ignoradas, ausentes, not sozinho, ext, so):
                if not ha_ordem():
                    avisar("pasta_inacessivel")
                    pronto = True  # a conferência automática percebe quando ela voltar
                continue
            ext.a_conferir -= alvos
            tempos = {}
            if not so_externos:
                completo = True
                conferiu = time.monotonic()
                duracao = conferiu - inicio
                tempos = {"conferencia": duracao}
            lidos = indice.resumo(con, ext.fora())["pendentes"]
            quieto = sozinho and lidos <= POUCAS and not andando
            if not quieto:
                andando = True
                avisar("lendo")
            inicio = time.monotonic()
            ler_tudo(nada if quieto else lambda onde: avisar("lendo", onde))
            if lidos:
                tempos |= {"leitura": time.monotonic() - inicio, "lidos": lidos - indice.resumo(con, ext.fora())["pendentes"]}
            indice.gravar_config(con, "tempos", (indice.ler_config(con, "tempos") or {}) | tempos)
            if not ordens:
                avisar("pronto")
                pronto, andando = True, False
    finally:
        for l in leitores:
            l.encerrar()
        con.close()


class Indexador:
    """Lado da tela: liga, dá ordens e recebe o andamento."""

    def __init__(self, pasta_dados: Path, so_pasta: str | None = None):
        """Com "so_pasta", a busca começa limitada a uma pasta. Usado nos testes."""
        self._pasta, self._so_pasta = str(pasta_dados), so_pasta
        self.andamento = {
            "fase": "procurando", "pasta": None, "onde": "", "discos": [], "externos": [],
            "total": 0, "pendentes": 0, "erros": 0, "escaneados": 0, "paginas": 0, "paginas_faltam": 0,
        }
        self._iniciar()

    def _iniciar(self):
        ctx = mp.get_context("spawn")
        self._canal, filho = ctx.Pipe()
        self._processo = ctx.Process(target=_rodar, args=(self._pasta, filho, self._so_pasta))
        self._processo.start()
        self._so_pasta = None  # se o processo for religado, vale o que ficou gravado
        filho.close()
        self._ligado_em = time.monotonic()

    def _ordem(self, *o):
        try:
            self._canal.send(o)
        except OSError:
            pass

    def escolher_lugar(self, pasta: str | None):
        """None é o computador inteiro."""
        self._ordem("lugar", pasta)

    def atualizar(self):
        self._ordem("atualizar")

    def externo(self, id_: str, incluir: bool, nome: str):
        """Resposta da pessoa sobre um pen drive. Falso tira da busca o que era dele."""
        self._ordem("externo", id_, incluir, nome)

    def conferir(self) -> dict:
        """Chamado de tempos em tempos. Religa o processo se ele tiver caído."""
        try:
            while self._canal.poll():
                self.andamento = self._canal.recv()
        except (EOFError, OSError):
            pass
        if not self._processo.is_alive() and time.monotonic() - self._ligado_em > 15:
            registro.anotar("indexador_religado", f"codigo={self._processo.exitcode}")
            self._canal.close()
            self._iniciar()
        return self.andamento

    def encerrar(self):
        self._ordem("sair")
        self._processo.join(10)
        if self._processo.is_alive():
            self._processo.kill()
            self._processo.join(5)
