"""Junta tudo que há sobre um CPF, um CNPJ ou uma matrícula de imóvel.

Mostra o que está nos documentos e o que aparece por perto. Não afirma quem é o dono:
isso a pessoa confere abrindo o documento.
"""

import re
import time
from collections import Counter
from dataclasses import dataclass, field

from . import indice
from .consulta import interpretar
from .documento import Mapa, abrir_texto
from .normalizar import (
    PREFIXO_MATRICULA, cnpj_valido, cpf_valido, dobrar, eh_numero_curto, marcas_matricula, separar,
)
from .trecho import achar

LIMITE = 200
TEMPO = 12.0  # segundos; depois disso mostra o que já juntou


@dataclass(frozen=True)
class Alvo:
    tipo: str  # cpf, cnpj ou matricula
    numero: str

    @property
    def titulo(self) -> str:
        n = self.numero.upper()
        if self.tipo == "cpf":
            return f"CPF {n[:3]}.{n[3:6]}.{n[6:9]}-{n[9:]}"
        if self.tipo == "cnpj":
            return f"CNPJ {n[:2]}.{n[2:5]}.{n[5:8]}/{n[8:12]}-{n[12:]}"
        return f"Matrícula {int(n):,}".replace(",", ".")

    @property
    def busca(self) -> str:
        """O que digitar para achar estes arquivos."""
        return f"matrícula {self.numero}" if self.tipo == "matricula" else self.numero


@dataclass
class Ficha:
    alvo: Alvo
    total: int = 0
    documentos: list = field(default_factory=list)  # indice.Resultado, do mais novo para o mais antigo
    nomes: list = field(default_factory=list)  # (nome, em quantos arquivos)
    outros: list = field(default_factory=list)  # (Alvo, em quantos arquivos)
    especies: list = field(default_factory=list)  # (tipo de documento, quantos)
    vencimentos: list = field(default_factory=list)
    completa: bool = True


def identificar(digitado: str) -> Alvo | None:
    """O que foi digitado tem um único CPF, CNPJ ou número de matrícula?"""
    c = interpretar(digitado)
    alvos = set()
    for p in c.partes:
        if len(p.termos) != 1:
            continue
        t = p.termos[0]
        if cpf_valido(t):
            alvos.add(Alvo("cpf", t))
        elif cnpj_valido(t):
            alvos.add(Alvo("cnpj", t))
        elif eh_numero_curto(t) and (c.rotulo_matricula or len(c.partes) == 1):
            alvos.add(Alvo("matricula", t))
    return alvos.pop() if len(alvos) == 1 else None


def _onde(alvo: Alvo) -> tuple[str, list]:
    if alvo.tipo == "matricula":
        # Nos mapas o número costuma ser o próprio nome do item, sem a palavra "matrícula".
        return (
            """a.id IN (SELECT rowid FROM busca WHERE busca MATCH ?)
               OR (a.tipo = 'mapa' AND a.id IN (SELECT rowid FROM busca WHERE busca MATCH ?))""",
            [f'"{PREFIXO_MATRICULA}{alvo.numero}"', f'"{alvo.numero}"'],
        )
    return "a.id IN (SELECT rowid FROM busca WHERE busca MATCH ?)", [f'"{alvo.numero}"']


def quantos(con, alvo: Alvo) -> int:
    cond, args = _onde(alvo)
    return con.execute(f"SELECT count(*) FROM arquivos a WHERE {cond}", args).fetchone()[0]


def montar(con, alvo: Alvo, desistir=lambda: False) -> Ficha:
    cond, args = _onde(alvo)
    f = Ficha(alvo, quantos(con, alvo))
    linhas = con.execute(
        f"""SELECT a.* FROM arquivos a WHERE {cond}
            ORDER BY CASE WHEN a.criado_aprox THEN a.modificado ELSE a.criado END DESC, a.id LIMIT ?""",
        [*args, LIMITE],
    ).fetchall()
    consulta = interpretar(alvo.numero)
    nomes, escrito, outros, especies = Counter(), {}, Counter(), Counter()
    fim = time.monotonic() + TEMPO
    for r in linhas:
        if desistir():
            break
        if time.monotonic() > fim:
            f.completa = False
            break
        doc = indice.resultado(con, r, consulta)
        f.documentos.append(doc)
        c = con.execute("SELECT texto, mapa FROM conteudo WHERE id = ?", (r["id"],)).fetchone()
        texto = abrir_texto(c["texto"]) if c else ""
        especies[especie(r["nome"], texto, r["tipo"])] += 1
        if not texto:
            continue
        perto_nomes, perto_numeros = _perto(texto, Mapa(c["mapa"]), consulta, alvo)
        for n in perto_nomes:
            chave = _chave(n)
            # "JOAO DA SILVA" e "João da Silva" são o mesmo nome; mostra o mais bem escrito.
            if chave not in escrito or (escrito[chave].isupper() and not n.isupper()) or (escrito[chave].isascii() and not n.isascii()):
                escrito[chave] = n
        nomes.update({_chave(n) for n in perto_nomes})
        outros.update(perto_numeros)
    f.completa = f.completa and len(f.documentos) == f.total
    f.nomes = [(escrito[k], n) for k, n in nomes.most_common(6)]
    f.outros = outros.most_common(12)
    f.especies = especies.most_common()
    f.vencimentos = indice.vencimentos(con, ids=[d.id for d in f.documentos])
    return f


# ---------- nomes e números por perto ----------

_LETRA, _MINUSCULA = "A-ZÀ-ÖØ-Þ", "a-zß-öø-ÿ"
_PALAVRA = rf"(?:[{_LETRA}][{_MINUSCULA}]+(?:['’-][{_LETRA}]?[{_MINUSCULA}]+)*|[{_LETRA}]{{2,}})"
_NOME = re.compile(rf"(?<![{_LETRA}{_MINUSCULA}0-9]){_PALAVRA}(?:[ \t]+(?:d[aeo]s?[ \t]+|D[AEO]S?[ \t]+)?{_PALAVRA}){{1,7}}(?![{_MINUSCULA}0-9])")
_LIGA = {"da", "de", "do", "das", "dos"}
# Palavras que aparecem com maiúscula em documentos e não são nome de gente nem de empresa.
_NAO_NOME = frozenset(
    """escritura contrato certidao procuracao recibo declaracao matricula imovel imoveis registro cartorio oficio
    comarca tabeliao tabelionato notas livro folha folhas compra venda compromisso locacao aluguel vendedor vendedora
    vendedores comprador compradora compradores outorgante outorgantes outorgado outorgada outorgados locador locadora
    locatario locataria fiador fiadora testemunha testemunhas inscrito inscrita portador portadora residente
    domiciliado brasileiro brasileira casado casada solteiro solteira viuvo viuva divorciado divorciada cpf cnpj rg
    cep ssp rua avenida av travessa rodovia estrada praca alameda bairro lote quadra gleba municipio estado cidade
    republica federativa brasil federal estadual municipal ministerio secretaria receita prefeitura fazenda publica
    nacional telefone celular email data valor total nome endereco numero cliente clientes lista cadastro
    pagina segunda primeira terceira clausula objeto partes presente instrumento particular publico geral janeiro
    fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro recebi eu senhor senhora sr sra
    dr dra documento identidade nacionalidade profissao estado civil protocolo processo validade vencimento emissao
    razao social inscricao folder anexo item area terreno situado localizado proprietario proprietaria
    proprietarios transmitente adquirente credor devedor sitio fazenda chacara loteamento condominio residencial edificio apartamento""".split()
)


def _chave(nome: str) -> str:
    """"João da Silva" e "JOAO SILVA" contam como o mesmo nome."""
    return " ".join(p for p in dobrar(nome).split() if p not in _LIGA)


def _nomes(trecho: str) -> list[tuple[int, str]]:
    achados = []
    for m in _NOME.finditer(trecho):
        # Corta nas palavras que não são nome: "Vendedor João Silva" vira "João Silva".
        atual, inicio = [], 0
        for p in [*re.finditer(r"\S+", m[0]), None]:
            dobrada = dobrar(p[0]) if p else ""
            if p and dobrada not in _NAO_NOME:
                if not atual:
                    if dobrada in _LIGA:
                        continue
                    inicio = p.start()
                atual.append(p[0])
                continue
            while atual and dobrar(atual[-1]) in _LIGA:
                atual.pop()
            if sum(dobrar(x) not in _LIGA for x in atual) >= 2:
                achados.append((m.start() + inicio, " ".join(atual)))
            atual = []
    return achados


def _perto(texto: str, mapa: Mapa, consulta, alvo: Alvo) -> tuple[set[str], set[Alvo]]:
    nomes, numeros = set(), set()
    for ini, fim, _ in achar(dobrar(texto), consulta)[:20]:
        if bloco := mapa.bloco(ini, len(texto)):
            # Planilha e mapa: só a própria linha ou item, para não misturar com o vizinho.
            a, b = bloco
            b = min(b, a + 3000)
            nomes.update(n for _, n in _nomes(texto[a:b].replace(" | ", "\n")))
        else:
            a, b = max(0, ini - 300), min(len(texto), fim + 300)
            antes = _nomes(texto[max(0, ini - 220) : ini])
            depois = _nomes(texto[fim : fim + 90])
            if alvo.tipo == "matricula":
                nomes.update(n for _, n in antes[-2:] + depois[:1])
            else:
                # O nome vem quase sempre antes do CPF. Só na falta dele vale o de depois.
                nomes.update(n for _, n in antes[-1:] or depois[:1])
        numeros |= _numeros(dobrar(texto[a:b]))
    numeros.discard(alvo)
    return nomes, numeros


def _numeros(dobrado: str) -> set[Alvo]:
    termos, _ = separar(dobrado)
    achados = {Alvo("cpf", t.texto) for t in termos if cpf_valido(t.texto)}
    achados |= {Alvo("cnpj", t.texto) for t in termos if cnpj_valido(t.texto)}
    marcas = (m.removeprefix(PREFIXO_MATRICULA) for m in marcas_matricula(termos))
    # Números muito curtos perto de "matrícula" costumam ser livro, folha ou dia.
    return achados | {Alvo("matricula", m) for m in marcas if len(m) >= 4 and not re.fullmatch(r"(19|20)\d\d", m)}


_ESPECIES = (
    ("Procuração", r"procuracao"), ("Escritura", r"escritura"), ("Certidão", r"certidao"),
    ("Contrato", r"contrato|compromisso de compra"), ("Recibo", r"recibo|recebi de"), ("Declaração", r"declaracao"),
    ("Laudo", r"laudo"), ("Memorial descritivo", r"memorial descritivo"),
)
_DO_TIPO = {"excel": "Planilha", "mapa": "Mapa", "slides": "Apresentação"}


def especie(nome: str, texto: str, tipo: str) -> str:
    if tipo in _DO_TIPO:
        return _DO_TIPO[tipo]
    for onde in (dobrar(nome), dobrar(texto[:300])):
        for rotulo, padrao in _ESPECIES:
            if re.search(rf"(?<![a-z])(?:{padrao})", onde):
                return rotulo
    return "Outro documento"
