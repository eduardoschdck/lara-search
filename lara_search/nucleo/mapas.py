"""Google Earth: .kml, .kmz e "Meus lugares". Só leitura, e sem seguir ligações da internet."""

import re
import zipfile
from dataclasses import dataclass
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from defusedxml.ElementTree import ParseError, fromstring

from .documento import Documento, ErroLeitura

_MAX = 300_000_000
_ITENS = ("Placemark", "GroundOverlay", "PhotoOverlay")
_PASTAS = ("Folder", "Document")
_FORMAS = ("Point", "LineString", "LinearRing", "Polygon", "MultiGeometry", "MultiTrack", "Track")
KML = "http://www.opengis.net/kml/2.2"


@dataclass
class Lugar:
    nome: str
    pasta: str
    descricao: str
    ponto: tuple[float, float] | None  # latitude, longitude
    no: ET.Element


def _nome(el) -> str:
    return el.tag.rsplit("}", 1)[-1] if isinstance(el.tag, str) else ""


def _filho(el, nome) -> str:
    return next(((f.text or "").strip() for f in el if _nome(f) == nome), "")


def _raizes(caminho: str):
    with open(caminho, "rb") as f:
        compactado = f.read(4).startswith(b"PK")
    if not compactado:
        with open(caminho, "rb") as f:
            dados = f.read(_MAX + 1)
        if len(dados) > _MAX:
            raise ErroLeitura("grande")
        yield _abrir_xml(dados)
        return
    with zipfile.ZipFile(caminho) as z:
        partes = [i for i in z.infolist() if i.filename.lower().endswith(".kml")]
        if not partes:
            raise ErroLeitura("corrompido")
        if any(i.flag_bits & 1 for i in partes):
            raise ErroLeitura("senha")
        if sum(i.file_size for i in partes) > _MAX:
            raise ErroLeitura("grande")
        for i in partes:
            yield _abrir_xml(z.read(i))


def _abrir_xml(dados: bytes):
    try:
        return fromstring(dados)
    except ParseError:
        # Há programas que gravam prefixos (gx:, xsi:) sem declarar.
        limpo = re.sub(rb"<(/?)[A-Za-z_][\w.-]*:", rb"<\1", dados)
        limpo = re.sub(rb"\s[A-Za-z_][\w.-]*:[\w.-]+\s*=\s*(\"[^\"]*\"|'[^']*')", b"", limpo)
        return fromstring(limpo)


def lugares(caminho: str):
    """Todos os itens, sempre na mesma ordem."""
    for raiz in _raizes(caminho):
        pilha = [(raiz, "")]
        while pilha:
            el, pasta = pilha.pop()
            tipo = _nome(el)
            if tipo in _ITENS:
                yield _lugar(el, pasta)
                continue
            if tipo in _PASTAS:
                nome = _filho(el, "name")
                descricao = _texto(_filho(el, "description"))
                pasta = " › ".join(p for p in (pasta, nome) if p)
                if descricao:
                    yield Lugar(nome, pasta, descricao, None, el)
            pilha.extend((f, pasta) for f in reversed(el))


def _texto(descricao: str) -> str:
    from .leitores import texto_html

    if "<" in descricao or "&" in descricao:
        descricao = texto_html(descricao)
    return re.sub(r"\s+", " ", descricao).strip()


def _lugar(el, pasta) -> Lugar:
    partes = [_texto(_filho(el, "description")), _filho(el, "address"), _filho(el, "phoneNumber")]
    for f in el.iter():
        if _nome(f) == "Data":
            partes.append(f"{f.get('name') or ''}: {_filho(f, 'value')}")
        elif _nome(f) == "SimpleData":
            partes.append(f"{f.get('name') or ''}: {(f.text or '').strip()}")
    return Lugar(_filho(el, "name"), pasta, " ".join(p for p in partes if p), _ponto(el), el)


def _ponto(el) -> tuple[float, float] | None:
    """O ponto, ou o meio do primeiro desenho."""
    for f in el.iter():
        if _nome(f) == "coordinates" and (f.text or "").strip():
            pares = []
            for c in f.text.split():
                try:
                    lon, lat = map(float, c.split(",")[:2])
                except ValueError:
                    continue
                if abs(lat) <= 90 and abs(lon) <= 180:
                    pares.append((lat, lon))
            if pares:
                lats, lons = zip(*pares)
                return round((min(lats) + max(lats)) / 2, 7), round((min(lons) + max(lons)) / 2, 7)
    try:
        achados = {_nome(f): float(f.text) for f in el.iter() if _nome(f) in ("latitude", "longitude", "north", "south", "east", "west")}
        if "latitude" in achados:
            return achados["latitude"], achados["longitude"]
        return (achados["north"] + achados["south"]) / 2, (achados["east"] + achados["west"]) / 2
    except (KeyError, TypeError, ValueError):
        return None


def ler_mapa(caminho: str) -> Documento:
    doc = Documento(unidade="item")
    try:
        for n, l in enumerate(lugares(caminho)):
            doc.abas.append([l.nome, l.pasta, *(l.ponto or (None, None))])
            if not doc.juntar(" | ".join(p for p in (l.nome, l.descricao, l.pasta) if p), n):
                break
    except (ParseError, zipfile.BadZipFile):
        raise ErroLeitura("corrompido") from None
    return doc


def recortar(caminho: str, n: int, nome: str, ponto) -> str:
    """Um KML só com o item pedido, para o programa de mapas ir direto nele."""
    formas = ""
    try:
        for i, l in enumerate(lugares(caminho)):
            if i == n:
                if l.nome == nome:
                    ET.register_namespace("", KML)
                    formas = "".join(
                        ET.tostring(f, encoding="unicode") for f in l.no if _nome(f) in _FORMAS
                    )
                break
    except (OSError, ErroLeitura, ParseError, zipfile.BadZipFile):
        pass  # o arquivo mudou ou está em um disco desligado: mostra só o ponto
    if not formas:
        formas = f"<Point><coordinates>{ponto[1]},{ponto[0]},0</coordinates></Point>"
    return (
        f'<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="{KML}"><Document><name>Lara Search</name>'
        "<Style id=\"l\"><LineStyle><color>ff52b75b</color><width>4</width></LineStyle>"
        "<PolyStyle><color>5552b75b</color></PolyStyle></Style>"
        f"<Placemark><name>{escape(nome or 'Lugar encontrado')}</name><styleUrl>#l</styleUrl>{formas}</Placemark></Document></kml>"
    )
