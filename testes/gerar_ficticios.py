"""Cria arquivos de teste. Todas as pessoas, CPFs e CNPJs são inventados.

Uso: python -m testes.gerar_ficticios PASTA
"""

import datetime as dt
import io
import os
import shutil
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


if __name__ == "__main__":
    destino = Path(sys.argv[1])
    gerar(destino)
    print(f"Arquivos fictícios criados em: {destino}")
