"""Cria arquivos de teste. Todas as pessoas, CPFs e CNPJs são inventados.

Uso: python -m testes.gerar_ficticios PASTA
"""

import datetime as dt
import io
import os
import shutil
import struct
import sys
import zipfile
from pathlib import Path

import docx
import msoffcrypto
import openpyxl
import xlwt
from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from xlwt.CompoundDoc import XlsDoc

MODELOS = Path(__file__).parent / "modelos"
CPF = "123.456.789-09"
CPF_ZERO = "012.345.678-90"
CNPJ = "11.222.333/0001-81"
CNPJ_LETRAS = "12.ABC.345/01DE-35"


def word(caminho, paragrafos, criado=None, cabecalho="", rodape="", tabela=()):
    d = docx.Document()
    for p in paragrafos:
        d.add_paragraph(p)
    if cabecalho:
        d.sections[0].header.paragraphs[0].text = cabecalho
    if rodape:
        d.sections[0].footer.paragraphs[0].text = rodape
    if tabela:
        t = d.add_table(len(tabela), len(tabela[0]))
        for i, linha in enumerate(tabela):
            for j, v in enumerate(linha):
                t.cell(i, j).text = v
    d.core_properties.created = criado or dt.datetime(2022, 5, 10, 12)
    d.save(caminho)


def excel(caminho, abas, criado=None):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for nome, celulas in abas.items():
        s = wb.create_sheet(nome)
        for ref, v in celulas.items():
            s[ref] = v
    wb.properties.created = criado or dt.datetime(2022, 6, 1, 12)
    wb.save(caminho)


def pdf(caminho, paginas):
    c = canvas.Canvas(str(caminho))
    for linhas in paginas:
        for i, l in enumerate(linhas):
            c.drawString(60, 780 - 20 * i, l)
        c.showPage()
    c.save()


def escaneado(caminho, *paginas, giro=0):
    """Páginas que são só imagem, como as de um scanner."""
    imagens = []
    for texto in paginas:
        img = Image.new("RGB", (2480, 3508), "white")
        ImageDraw.Draw(img).text((200, 200), texto, fill="black", font_size=60, spacing=30)
        imagens.append(img.rotate(giro, expand=True))
    imagens[0].save(caminho, "PDF", resolution=300, save_all=True, append_images=imagens[1:])


KML = '''<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>Terrenos</name>
<Folder><name>Clientes</name>
<Placemark><name>Matrícula 12.345</name><description><![CDATA[<b>Sítio</b> de João Pereira da Silva<br>CPF 123.456.789-09]]></description>
<Polygon><outerBoundaryIs><LinearRing><coordinates>-48.5,-27.6,0 -48.4,-27.6,0 -48.4,-27.5,0 -48.5,-27.5,0 -48.5,-27.6,0</coordinates></LinearRing></outerBoundaryIs></Polygon></Placemark>
<Placemark><name>Chácara Fictícia</name><gx:balloonVisibility>1</gx:balloonVisibility><Point><coordinates>-49.25,-25.43,0</coordinates></Point></Placemark>
</Folder>
<Placemark><name>Sem lugar</name><description>Anotação de Eulália</description></Placemark>
</Document></kml>'''


def vencimento_ficticio(dias: int) -> dt.date:
    return dt.date.today() + dt.timedelta(days=dias)


def data_arquivo(caminho, ano, mes, dia):
    t = dt.datetime(ano, mes, dia, 12).timestamp()
    os.utime(caminho, (t, t))


def gerar(raiz: Path):
    raiz.mkdir(parents=True, exist_ok=True)
    contratos, planilhas, imoveis, outros = (raiz / n for n in ("Contratos", "Planilhas", "Imóveis", "Outros"))
    for p in (contratos, planilhas, imoveis, outros):
        p.mkdir(exist_ok=True)

    word(contratos / "Contrato de compra.docx",
         ["Vendedor: João Pereira da Silva, brasileiro, casado.", f"Inscrito no CPF {CPF}, residente na Rua das Flores."],
         cabecalho="Imobiliária Fictícia Horizonte", rodape="Testemunha Benedita",
         tabela=[["Comprador", "Telefone"], ["Antônio Gonçalves", "(11) 5555-0100"]])
    word(contratos / "Recibo sem pontos.docx", ["Recebi de JOAO DA SILVA, cpf 12345678909, o valor de R$ 12.345,00."])
    word(contratos / "Ata de reunião.docx",
         ["Presentes: João Batista e Carla Nunes.", *["Assunto geral sem importância."] * 60, "Secretária: Marta Silva."])
    word(contratos / "Contrato social.docx", [f"Empresa Alfa Fictícia, CNPJ {CNPJ}.", f"Empresa Beta Fictícia, CNPJ {CNPJ_LETRAS}."])
    shutil.copy(MODELOS / "procuracao_antiga.doc", contratos / "Procuração antiga.doc")

    excel(planilhas / "Clientes.xlsx", {
        "Resumo": {"A1": "Lista de clientes"},
        "2023": {"B2": "Nome", "C2": "CPF", "B14": "João Silva", "C14": 12345678909, "B15": "Célia Prado", "C15": 1234567890},
        "Empresas": {"A1": "CNPJ", "A2": 11222333000181, "A3": "12ABC34501DE35", "A4": CNPJ},
    })
    excel(planilhas / "Imóveis.xlsx", {"Lista": {"A1": "Matrícula", "B1": "Bairro", **{f"A{i}": 500 + i for i in range(2, 40)}, "A40": 12345, "B40": "Centro"}})
    x = xlwt.Workbook()
    x.add_sheet("Capa").write(0, 0, "Planilha antiga")
    a = x.add_sheet("Dados")
    a.write(4, 2, "José Araújo")
    a.write(4, 3, 1234567890)
    x.save(str(planilhas / "Cadastro antigo.xls"))

    pdf(imoveis / "Escritura.pdf", [["Escritura de compra e venda"], ["Segunda página"], ["Outorgante: João Pereira Silva", f"CPF {CPF}", "Matrícula nº 12.345 do Registro de Imóveis"]])
    pdf(imoveis / "Certidão.pdf", [["Certidão do imóvel de matr. 12345."]])
    pdf(imoveis / "Outra matrícula.pdf", [["Matrícula 112.345 e matrícula 123456, livro 2."]])
    pdf(outros / "Protocolo.pdf", [["Protocolo de entrega 12345 recebido."]])

    # Copiado: a data do Windows é a da cópia; a de dentro do documento é a verdadeira.
    word(outros / "original.docx", ["Declaração de Raimunda Copiada."], criado=dt.datetime(2015, 3, 20, 12))
    (outros / "Declaração copiada.docx").write_bytes((outros / "original.docx").read_bytes())
    (outros / "original.docx").unlink()

    escaneado(outros / "Documento escaneado.pdf", "PROCURAÇÃO\nOutorgante: Osvaldo Escaneado",
              f"Inscrito no CPF {CPF}\nImóvel de matrícula 12.345")
    escaneado(outros / "Folha em branco.pdf", "")

    (imoveis / "Terrenos.kml").write_text(KML, "utf-8")
    with zipfile.ZipFile(imoveis / "Fazendas.kmz", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("doc.kml", KML.replace("Matrícula 12.345", "Fazenda Boa Fictícia").replace("João Pereira da Silva", "Eulália"))

    pdf(imoveis / "Certidão com prazo.pdf", [[
        "Certidão negativa do imóvel de matr. 98765.", f"Emitida em {vencimento_ficticio(-20):%d/%m/%Y}.", "Válida por 30 (trinta) dias."]])
    word(contratos / "Contrato de aluguel.docx", [
        "Contrato de locação. Locatária: Zuleica Fictícia Prado.", f"O contrato tem vigência até {vencimento_ficticio(60):%d/%m/%Y}."])
    excel(planilhas / "Seguros.xlsx", {"Apólices": {
        "A1": "Cliente", "B1": "Vencimento", "A2": "Eulália Fictícia", "B2": vencimento_ficticio(5), "A3": "Gumercindo Fictício", "B3": vencimento_ficticio(-400)}})
    (outros / "Danificado.docx").write_bytes(b"PK\x03\x04 isto nao e um documento")
    (outros / "Danificado.xls").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600)
    (outros / "Danificado.pdf").write_bytes(b"%PDF-1.4 quebrado")
    (outros / "Vazio.pdf").write_bytes(b"")
    (outros / "Página salva.xls").write_text("<html><table><tr><td>Extrato</td><td>Quitéria Página</td></tr></table></html>", "utf-8")
    (outros / "~$Contrato.docx").write_bytes(b"temporario")

    mem = io.BytesIO()
    pdf(outros / "tmp.pdf", [["Segredo"]])
    w = PdfWriter(clone_from=PdfReader(outros / "tmp.pdf"))
    w.encrypt("senha-ficticia")
    w.write(outros / "Com senha.pdf")
    (outros / "tmp.pdf").unlink()
    word(mem, ["Segredo"])
    mem.seek(0)
    with open(outros / "Com senha.docx", "wb") as f:
        msoffcrypto.OfficeFile(mem).encrypt("senha-ficticia", f)

    for c, d in ((contratos / "Contrato de compra.docx", (2024, 3, 12)), (contratos / "Recibo sem pontos.docx", (2021, 8, 5)),
                 (planilhas / "Clientes.xlsx", (2023, 8, 5)), (imoveis / "Escritura.pdf", (2019, 11, 20)),
                 (imoveis / "Certidão.pdf", (2018, 12, 31))):
        data_arquivo(c, *d)


def pptx(caminho, slides, notas=(), criado="2022-04-05T12:00:00Z"):
    """Os slides ficam gravados na ordem contrária, como depois de uma pessoa mudar a ordem."""
    ns = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    rels = '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'

    def corpo(tag, linhas):
        ps = "".join(f"<a:p><a:r><a:t>{l}</a:t></a:r></a:p>" for l in linhas)
        return f"<p:{tag} {ns}><p:cSld><p:spTree><p:sp><p:txBody>{ps}</p:txBody></p:sp></p:spTree></p:cSld></p:{tag}>"

    n = len(slides)
    with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("ppt/presentation.xml", f'<p:presentation {ns}><p:sldIdLst>' + "".join(
            f'<p:sldId id="{256 + i}" r:id="rId{n - i}"/>' for i in range(n)) + "</p:sldIdLst></p:presentation>")
        z.writestr("ppt/_rels/presentation.xml.rels", rels + "".join(
            f'<Relationship Id="rId{i}" Type="{rel}/slide" Target="slides/slide{i}.xml"/>' for i in range(1, n + 1)) + "</Relationships>")
        for i, linhas in enumerate(slides):
            z.writestr(f"ppt/slides/slide{n - i}.xml", corpo("sld", linhas))
        for i, linhas in dict(notas).items():
            z.writestr(f"ppt/slides/_rels/slide{n - i}.xml.rels", f'{rels}<Relationship Id="rId1" Type="{rel}/notesSlide" Target="../notesSlides/n{i}.xml"/></Relationships>')
            z.writestr(f"ppt/notesSlides/n{i}.xml", corpo("notes", linhas))
        z.writestr("docProps/core.xml", '<c:coreProperties xmlns:c="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
                   f'xmlns:d="http://purl.org/dc/terms/"><d:created>{criado}</d:created></c:coreProperties>')


def ppt_antigo(caminho, textos, modelo="Clique para editar", senha=False):
    """Só o necessário de um PowerPoint 97-2003."""
    def reg(tipo, dados, caixa=False):
        return struct.pack("<HHI", 0xF if caixa else 0, tipo, len(dados)) + dados

    def texto(t):
        return reg(0x0FA8, t.encode("latin-1")) if t.isascii() else reg(0x0FA0, t.encode("utf-16-le"))

    dados = reg(0x03F8, reg(0x0FF0, texto(modelo), True), True)
    dados += reg(0x03E8, reg(0x0FF0, b"".join(map(texto, textos)), True) + reg(0x03EA, b"\0" * 8), True)
    dados += reg(0x03EE, texto(textos[0]), True)
    dados = dados.ljust(4096, b"\0")  # o formato guarda arquivos pequenos de outro jeito
    if senha:
        dados = os.urandom(4096)
    XlsDoc().save(str(caminho), dados)
    # O gravador só sabe fazer Excel: troca o nome da parte de dentro.
    b = Path(caminho).read_bytes()
    velho = "Workbook\0".encode("utf-16-le").ljust(64, b"\0")
    i = b.index(velho)
    novo = "PowerPoint Document\0".encode("utf-16-le")
    Path(caminho).write_bytes(b[:i] + novo.ljust(64, b"\0") + struct.pack("<H", len(novo)) + b[i + 66 :])


ODF = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
       'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" '
       'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" xmlns:meta="urn:oasis:names:tc:opendocument:xmlns:meta:1.0"')


def odf(caminho, tipo, corpo, estilos="", criado="2021-02-03T10:00:00.123456789", senha=False):
    """"tipo": text, spreadsheet ou presentation."""
    mime = f"application/vnd.oasis.opendocument.{tipo}"
    cifra = "<manifest:encryption-data/>" if senha else ""
    with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("mimetype", mime, zipfile.ZIP_STORED)
        z.writestr("content.xml", f'<office:document-content {ODF} office:version="1.2"><office:body><office:{tipo}>{corpo}</office:{tipo}></office:body></office:document-content>')
        z.writestr("styles.xml", f"<office:document-styles {ODF}>{estilos}</office:document-styles>")
        z.writestr("meta.xml", f"<office:document-meta {ODF}><office:meta><meta:creation-date>{criado}</meta:creation-date></office:meta></office:document-meta>")
        z.writestr("META-INF/manifest.xml", '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0">'
                   f'<manifest:file-entry manifest:full-path="/" manifest:media-type="{mime}">{cifra}</manifest:file-entry></manifest:manifest>')


def foto(caminho, linhas, fundo="#6b7f5a", tamanho=(1600, 1200), exif=0, letra=44):
    """Uma folha clara sobre a mesa. Sem linhas, só a mesa. "exif" 6 é o celular segurado em pé."""
    img = Image.effect_noise(tamanho, 40).convert("RGB")
    img = Image.blend(img, Image.new("RGB", tamanho, fundo), 0.7)
    if linhas:
        folha = Image.new("RGB", (1300, 900), "#f3f0e6")
        ImageDraw.Draw(folha).text((70, 70), "\n".join(linhas), fill="#222", font_size=letra, spacing=24)
        img.paste(folha, (150, 150))
    opcoes = {}
    if exif == 6:
        img = img.rotate(90, expand=True)
        dados = Image.Exif()
        dados[0x0112] = 6
        opcoes["exif"] = dados
    img.save(caminho, **opcoes)


def gerar_novos(raiz: Path):
    """Formatos que entraram na 0.8.0. Separados para conferir a atualização a partir de versões antigas."""
    p = raiz / "Formatos novos"
    p.mkdir(parents=True, exist_ok=True)
    pptx(p / "Apresentação.pptx", [["Loteamento Fictício"], ["Proprietária: Hermínia Slide", f"CPF {CPF}"]], {1: ["Lembrar da matrícula 55.444"]})
    ppt_antigo(p / "Reunião antiga.ppt", ["Pauta de Leocádia", "Comprovação de endereço"])
    odf(p / "Contrato livre.odt", "text", (
        "<text:tracked-changes><text:p>Texto apagado</text:p></text:tracked-changes><text:h>Contrato de cessão</text:h>"
        "<text:p>Cedente:<text:s text:c=\"2\"/>Ambrósio <text:span>Livre</text:span>, casado.</text:p>"
        "<table:table><table:table-row><table:table-cell><text:p>Matrícula 77.888</text:p></table:table-cell></table:table-row></table:table>"),
        "<office:master-styles><style:master-page><style:footer><text:p>Rodapé Jacira</text:p></style:footer></style:master-page></office:master-styles>")
    celulas = [["Cliente", "CPF"], ["Teodora Planilha", CPF]]
    odf(p / "Clientes livres.ods", "spreadsheet", '<table:table table:name="Lista">' + "".join(
        "<table:table-row>" + "".join(f'<table:table-cell office:value-type="string"><text:p>{c}</text:p></table:table-cell>' for c in l) + "</table:table-row>"
        for l in celulas) + "</table:table>")
    odf(p / "Slides livres.odp", "presentation", "".join(
        f"<draw:page><draw:frame><draw:text-box><text:p>{t}</text:p></draw:text-box></draw:frame></draw:page>" for t in ("Capa", "Doadora Filomena")))
    (p / "Anotações.txt").write_bytes("Ligar para Conceição Anotada\r\ntel. (11) 5555-0199".encode("cp1252"))
    foto(p / "IMG_0001.jpg", ["REPÚBLICA FEDERATIVA DO BRASIL", "REGISTRO GERAL", "NOME", "Marilda Prado Retratada", f"CPF {CPF}"])
    foto(p / "IMG_0002.jpg", ["RECIBO", "Recebi de Gumercindo Fotografado", "a quantia de R$ 350,00", "referente ao frete."], exif=6)
    foto(p / "IMG_0003.png", ["CONTRATO DE CESSÃO", "Cedente: Waldomiro Fictício Imagem", "Imóvel de matrícula 33.222"])
    foto(p / "Família na praia.jpg", [])


if __name__ == "__main__":
    destino = Path(sys.argv[1])
    (gerar_novos if "--novos" in sys.argv else gerar)(destino)
    print(f"Arquivos fictícios criados em: {destino}")
