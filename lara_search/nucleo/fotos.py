"""Fotos de documentos. As que não têm texto de documento ficam fora da busca."""

import re

from . import ocr
from .documento import Documento, ErroLeitura
from .normalizar import cnpj_valido, cpf_valido, dobrar, separar

EXTENSOES = (".jpg", ".jpeg", ".png")
LADO = 2400  # tamanho em que as letras são reconhecidas bem e sem demora
LADO_MINIMO = 300  # menor que isso é ícone ou miniatura
MAX_BYTES = 80_000_000
CONFIANCA_PALAVRA = 70
PALAVRAS = 6  # palavras bem reconhecidas para ser um documento
_DOCUMENTO = re.compile(
    r"\b(cpf|cnpj|rg|registro|identidade|contrato|recibo|recebi|matricula|escritura|procuracao|certidao|declaracao|"
    r"comprovante|pagamento|nota fiscal|boleto|vencimento|nascimento|assinatura|valor|total)\b"
)
_VOGAL = re.compile(r"[aeiou]")


def abrir_imagem(caminho: str, lado: int, ampliar=1.0):
    """A foto na posição certa, com o lado maior reduzido para "lado". Só lê o arquivo."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PySide6.QtGui import QImage, QImageReader, QPainter

    with open(caminho, "rb") as f:
        dados = QByteArray(f.read(MAX_BYTES + 1))
    if dados.size() > MAX_BYTES:
        raise ErroLeitura("grande")
    fonte = QBuffer(dados)
    fonte.open(QIODevice.OpenModeFlag.ReadOnly)
    QImageReader.setAllocationLimit(512)
    leitor = QImageReader(fonte)
    leitor.setAutoTransform(True)  # o celular anota de que lado a foto foi tirada
    tamanho = leitor.size()
    maior = max(tamanho.width(), tamanho.height())
    if maior > lado:
        leitor.setScaledSize(tamanho * (lado / maior))
    imagem = leitor.read()
    if imagem.isNull():
        raise ErroLeitura("corrompido")
    if imagem.hasAlphaChannel():  # transparente vira branco, e não preto
        folha = QImage(imagem.size(), QImage.Format.Format_RGB32)
        folha.fill(Qt.GlobalColor.white)
        p = QPainter(folha)
        p.drawImage(0, 0, imagem)
        p.end()
        imagem = folha
    maior = max(imagem.width(), imagem.height())
    if ampliar > 1 and maior < lado:
        imagem = imagem.scaled(
            imagem.size() * min(ampliar, lado / maior), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return imagem


def reconhecer(caminho: str) -> str:
    """O texto da foto, ou vazio se ela não parece ser de um documento."""
    from PySide6.QtGui import QImage, QTransform

    # As pequenas, como as do WhatsApp, são lidas melhor ampliadas.
    imagem = abrir_imagem(caminho, LADO, 2.0)
    if min(imagem.width(), imagem.height()) < LADO_MINIMO:
        return ""
    imagem = imagem.convertToFormat(QImage.Format.Format_Grayscale8)
    melhor, nota = ("", []), -100
    for giro in (0, 90, 270, 180):
        vez = imagem.transformed(QTransform().rotate(giro)) if giro else imagem
        texto, palavras, confianca = ocr.ler_imagem(bytes(vez.constBits()), vez.width(), vez.height(), 1, vez.bytesPerLine(), 250)
        if confianca > nota + 15:
            melhor, nota = (texto, palavras), confianca
        # Sem nada parecido com escrita, não adianta girar: é o caso das fotos de família.
        if nota >= CONFIANCA_PALAVRA or (giro == 0 and len(palavras) < 8):
            break
    texto = ocr.corrigir_numeros(melhor[0].strip())
    return texto if _de_documento(texto, melhor[1]) else ""


def _de_documento(texto: str, palavras: list[tuple[str, int]]) -> bool:
    boas = [p for p, c in palavras if c >= CONFIANCA_PALAVRA and sum(x.isalpha() for x in p) >= 3 and _VOGAL.search(dobrar(p))]
    if len(boas) >= PALAVRAS:
        return True
    dobrado = dobrar(texto)
    if len(boas) >= 3 and _DOCUMENTO.search(dobrado):
        return True
    return any(cpf_valido(t.texto) or cnpj_valido(t.texto) for t in separar(dobrado)[0])


def ler(texto: str) -> Documento:
    """O que foi reconhecido, no mesmo formato dos outros arquivos."""
    doc = Documento(unidade="foto")
    doc.juntar(texto, 1)
    return doc


def desenhar(caminho: str, largura: int) -> dict:
    """A foto para a janela "Ver", no mesmo formato da página de PDF."""
    from PySide6.QtGui import QImage

    imagem = abrir_imagem(caminho, max(largura, 400)).convertToFormat(QImage.Format.Format_RGB32)
    if imagem.width() > largura:
        imagem = imagem.scaledToWidth(largura)
    return {
        "largura": imagem.width(), "altura": imagem.height(), "passo": imagem.bytesPerLine(), "dados": bytes(imagem.constBits()),
        "marcas": [], "canais": 4,
    }
