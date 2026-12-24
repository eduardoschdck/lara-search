"""Tudo que depende do sistema passa por aqui. O resto do programa não sabe onde está rodando."""

import sys

if sys.platform == "win32":
    from .windows import (
        abrir_arquivo, abrir_mapa, baixa_prioridade, discos, meus_lugares, mostrar_na_pasta, pasta_dados,
        pastas_ignoradas, preparar_programa, so_na_nuvem,
    )
else:
    from .mac import (
        abrir_arquivo, abrir_mapa, baixa_prioridade, discos, meus_lugares, mostrar_na_pasta, pasta_dados,
        pastas_ignoradas, preparar_programa, so_na_nuvem,
    )

__all__ = [
    "abrir_arquivo", "abrir_mapa", "baixa_prioridade", "discos", "meus_lugares", "mostrar_na_pasta", "pasta_dados",
    "pastas_ignoradas", "preparar_programa", "so_na_nuvem",
]
