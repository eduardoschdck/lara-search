"""Desenha o ícone: uma folha com linhas e uma lupa. Só precisa rodar de novo se o desenho mudar."""

from pathlib import Path

from PIL import Image, ImageDraw

T = 1024
img = Image.new("RGBA", (T, T), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
AZUL, CLARO = "#1d5fa8", "#ffffff"
d.rounded_rectangle((32, 32, T - 32, T - 32), 200, fill=AZUL)
d.rounded_rectangle((230, 170, 690, 800), 50, fill=CLARO)
for y in (290, 390, 490):
    d.rounded_rectangle((310, y, 610, y + 40), 20, fill="#9dbbe0")
d.line((690, 720, 850, 880), fill=AZUL, width=170)
d.line((690, 720, 840, 870), fill="#ffc933", width=100)
d.ellipse((390, 420, 770, 800), fill=AZUL)
d.ellipse((420, 450, 740, 770), fill="#ffc933")
d.ellipse((475, 505, 685, 715), fill="#eaf1f8")

raiz = Path(__file__).parent
img.resize((256, 256), Image.LANCZOS).save(raiz.parent / "lara_search/tela/icone.png")
img.resize((256, 256), Image.LANCZOS).save(raiz / "icone.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
