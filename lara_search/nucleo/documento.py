"""O que um leitor devolve e como isso é guardado."""

import json
import zlib
from array import array
from bisect import bisect_right
from dataclasses import dataclass, field

from .normalizar import PREFIXO_MATRICULA, dobrar, limpar, marcas_matricula, separar

VERSAO_LEITOR = 1
MAX_LETRAS = 20_000_000  # acima disso o arquivo é lido em parte


class ErroLeitura(Exception):
    """Leva só um código de motivo, nunca conteúdo do arquivo."""

    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


@dataclass
class Documento:
    """Texto com a posição de cada pedaço (página, ou aba/linha/coluna)."""

    criado: float | None = None
    unidade: str = ""  # "", "pagina" ou "celula"
    abas: list[str] = field(default_factory=list)
    paginas_sem_texto: list[int] = field(default_factory=list)
    extras: set[str] = field(default_factory=set)
    parcial: bool = False

    def __post_init__(self):
        self._pedacos: list[str] = []
        self._tamanho = 0
        self._inicios = array("I")
        self._a = array("I")
        self._b = array("I")
        self._c = array("I")

    def juntar(self, texto: str, a=0, b=0, c=0, separador="\n") -> bool:
        """Acrescenta um pedaço. Devolve False quando o limite foi atingido."""
        texto = limpar(texto)
        if self._tamanho + len(texto) > MAX_LETRAS:
            self.parcial = True
            return False
        if self.unidade:
            self._inicios.append(self._tamanho)
            self._a.append(a)
            self._b.append(b)
            self._c.append(c)
        self._pedacos.append(texto + separador)
        self._tamanho += len(texto) + len(separador)
        return True

    @property
    def texto(self) -> str:
        return "".join(self._pedacos)

    def preparar(self) -> dict:
        """Tudo que o índice precisa, pronto para gravar."""
        texto = self.texto
        termos, extras = separar(dobrar(texto))
        extras = set(extras) | self.extras | marcas_matricula(termos)
        partes = [self._inicios, self._a, self._b, self._c]
        cabeca = json.dumps({"u": self.unidade, "abas": self.abas, "n": len(self._inicios)}).encode()
        mapa = len(cabeca).to_bytes(4, "little") + cabeca + b"".join(p.tobytes() for p in partes)
        return {
            "termos": " ".join(t.texto for t in termos),
            "extras": " ".join(sorted(extras)),
            "texto": zlib.compress(texto.encode("utf-8", "replace"), 6),
            "mapa": zlib.compress(mapa, 6),
            "criado": self.criado,
            "parcial": self.parcial,
            "paginas_sem_texto": self.paginas_sem_texto,
            "vazio": not termos,
        }


def marcar_matricula(numero: str) -> str:
    return PREFIXO_MATRICULA + numero


def abrir_texto(blob: bytes) -> str:
    return zlib.decompress(blob).decode("utf-8")


def localizar(blob: bytes, posicao: int) -> str:
    """Diz onde fica uma posição do texto: 'Página 3' ou 'Aba "2023", célula B14'."""
    mapa = zlib.decompress(blob)
    tam = int.from_bytes(mapa[:4], "little")
    cabeca = json.loads(mapa[4 : 4 + tam])
    n = cabeca["n"]
    if not n:
        return ""
    colunas = []
    for i in range(4):
        v = array("I")
        base = 4 + tam + i * n * v.itemsize
        v.frombytes(mapa[base : base + n * v.itemsize])
        colunas.append(v)
    i = max(0, bisect_right(colunas[0], posicao) - 1)
    a, b, c = (col[i] for col in colunas[1:])
    if cabeca["u"] == "pagina":
        return f"Página {a}"
    return f'Aba "{cabeca["abas"][a]}", célula {letra_coluna(c)}{b}'


def letra_coluna(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s
