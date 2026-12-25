"""Processo descartável que lê um arquivo por vez. Se travar, é encerrado e trocado."""

import multiprocessing as mp
import os
import time

from .documento import ErroLeitura

TEMPO_LIMITE = 120.0
ARQUIVOS_POR_PROCESSO = 1000  # renova o processo para devolver memória


def _esta_na_nuvem(caminho) -> bool:
    from ..plataforma import so_na_nuvem

    try:
        return so_na_nuvem(os.stat(caminho, follow_symlinks=False))
    except OSError:
        return False


def _servir(canal):
    from ..plataforma import baixa_prioridade
    from . import fotos
    from .leitores import ler
    from .ocr import ler_pagina

    try:
        baixa_prioridade()
    except OSError:
        pass
    while True:
        try:
            # ("ler", caminho, páginas já lidas pelo OCR) ou ("ocr", caminho, página)
            modo, caminho, extra = canal.recv()
        except (EOFError, OSError, KeyboardInterrupt):
            return
        try:
            # Conferido antes de abrir, porque abrir já faria o download.
            if _esta_na_nuvem(caminho):
                resposta = ("erro", "nuvem")
            elif modo == "ocr" and caminho.lower().endswith(fotos.EXTENSOES):
                resposta = ("ok", fotos.reconhecer(caminho))
            elif modo == "ocr":
                resposta = ("ok", ler_pagina(caminho, extra))
            else:
                resposta = ("ok", ler(caminho, extra).preparar())
        except ErroLeitura as e:
            resposta = ("erro", e.motivo)
        except MemoryError:
            resposta = ("erro", "grande")
        except FileNotFoundError:
            resposta = ("erro", "sumiu")
        except PermissionError:
            resposta = ("erro", "em_uso")
        except Exception:
            resposta = ("erro", "corrompido")
        try:
            canal.send(resposta)
        except (OSError, KeyboardInterrupt):
            return


class Leitor:
    def __init__(self, tempo_limite=TEMPO_LIMITE, servir=_servir):
        self.tempo_limite = tempo_limite
        self._servir = servir
        self.tarefa = None
        self._processo = None
        self._iniciar()

    def _iniciar(self):
        ctx = mp.get_context("spawn")
        self.canal, filho = ctx.Pipe()
        self._processo = ctx.Process(target=self._servir, args=(filho,), daemon=True)
        self._processo.start()
        filho.close()
        self._lidos = 0

    def pedir(self, tarefa, pedido: tuple):
        if self._lidos >= ARQUIVOS_POR_PROCESSO:
            self.encerrar()
            self._iniciar()
        self.tarefa = tarefa
        self._desde = time.monotonic()
        try:
            self.canal.send(pedido)
        except OSError:
            pass  # processo caiu: receber() percebe e troca

    def receber(self):
        """None enquanto lê; senão ("ok", dados) ou ("erro", motivo)."""
        try:
            if self.canal.poll():
                resposta = self.canal.recv()
                self._lidos += 1
                self.tarefa = None
                return resposta
            if time.monotonic() - self._desde < self.tempo_limite:
                return None
            motivo = "tempo"
        except (EOFError, OSError):
            motivo = "travou"
        self.encerrar()
        self._iniciar()
        self.tarefa = None
        return ("erro", motivo)

    def encerrar(self):
        self._processo.kill()
        self._processo.join(5)
        self.canal.close()
