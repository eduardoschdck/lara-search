"""Tudo que depende do sistema passa por aqui. O resto do programa não sabe onde está rodando."""

import sys

if sys.platform == "win32":
    from .windows import abrir_arquivo, baixa_prioridade, mostrar_na_pasta, pasta_dados, preparar_programa
else:
    from .mac import abrir_arquivo, baixa_prioridade, mostrar_na_pasta, pasta_dados, preparar_programa

__all__ = ["abrir_arquivo", "baixa_prioridade", "mostrar_na_pasta", "pasta_dados", "preparar_programa"]
