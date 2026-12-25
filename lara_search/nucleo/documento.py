"""O que um leitor devolve e como isso é guardado."""

import json
import zlib
from array import array
from bisect import bisect_right
from dataclasses import dataclass, field

from . import vencimentos
from .normalizar import PREFIXO_MATRICULA, dobrar, limpar, marcas_matricula, separar

VERSAO_LEITOR = 3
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
    unidade: str = ""  # "", "pagina", "slide", "foto", "celula" ou "item"
    abas: list = field(default_factory=list)  # nomes das abas ou, nos mapas, [nome, pasta, latitude, longitude]
    paginas_sem_texto: list[int] = field(default_factory=list)
    extras: set[str] = field(default_factory=set)
    datas: dict = field(default_factory=dict)  # vencimentos de planilha: data -> trecho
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
            "vencimentos": self._vencimentos(texto),
        }


    def _vencimentos(self, texto) -> list[tuple[str, bool, str]]:
        achados = {d: (d, calculada, vencimentos.trecho(texto, pos)) for d, calculada, pos in vencimentos.achar(texto)}
        achados.update((d, (d, False, t)) for d, t in self.datas.items())
        return list(achados.values())


def marcar_matricula(numero: str) -> str:
    return PREFIXO_MATRICULA + numero


def abrir_texto(blob: bytes) -> str:
    return zlib.decompress(blob).decode("utf-8")


class Mapa:
    """Diz a que página, célula ou item pertence cada posição do texto."""

    def __init__(self, blob: bytes):
        mapa = zlib.decompress(blob)
        tam = int.from_bytes(mapa[:4], "little")
        cabeca = json.loads(mapa[4 : 4 + tam])
        self.unidade, self.abas, n = cabeca["u"], cabeca["abas"], cabeca["n"]
        self._colunas = []
        for i in range(4):
            v = array("I")
            base = 4 + tam + i * n * v.itemsize
            v.frombytes(mapa[base : base + n * v.itemsize])
            self._colunas.append(v)

    # Uma coluna para cada: onde começa o pedaço no texto e a posição dele no arquivo.
    inicios = property(lambda self: self._colunas[0])
    a = property(lambda self: self._colunas[1])
    b = property(lambda self: self._colunas[2])
    c = property(lambda self: self._colunas[3])

    def _indice(self, posicao: int) -> int:
        return max(0, bisect_right(self._colunas[0], posicao) - 1)

    def onde(self, posicao: int) -> tuple[int, int, int] | None:
        """(página, -, -), (aba, linha, coluna) ou (item, -, -)."""
        if not self._colunas[0]:
            return None
        i = self._indice(posicao)
        return tuple(c[i] for c in self._colunas[1:])

    def descrever(self, posicao: int) -> str:
        """'Página 3', 'Aba "2023", célula B14' ou 'Item "Sítio", pasta Clientes'."""
        if self.unidade == "foto" or not (o := self.onde(posicao)):
            return ""
        a, b, c = o
        if self.unidade == "pagina":
            return f"Página {a}"
        if self.unidade == "slide":
            return f"Slide {a}"
        if self.unidade == "item":
            nome, pasta = self.abas[a][:2]
            return f'Item "{nome or "sem nome"}"' + (f", pasta {pasta}" if pasta else "")
        return f'Aba "{self.abas[a]}", célula {letra_coluna(c)}{b}'

    def bloco(self, posicao: int, tamanho: int) -> tuple[int, int] | None:
        """Começo e fim da linha da planilha ou do item do mapa. None nos outros documentos."""
        if self.unidade not in ("celula", "item") or not self._colunas[0]:
            return None
        inicios, a, b, _ = self._colunas
        i = f = self._indice(posicao)
        while i and (a[i - 1], b[i - 1]) == (a[f], b[f]):
            i -= 1
        while f < len(inicios) and (a[f], b[f]) == (a[i], b[i]):
            f += 1
        return inicios[i], inicios[f] if f < len(inicios) else tamanho


def letra_coluna(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s
