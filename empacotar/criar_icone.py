"""Gera os ícones a partir do desenho original (lara-search-icone.webp).

O desenho não muda: só a margem vazia é retirada, para ele não ficar minúsculo no Windows.
Rodar de novo só se o original for trocado.
"""

from pathlib import Path

from PIL import Image

raiz = Path(__file__).parent
img = Image.open(raiz / "lara-search-icone.webp").convert("RGBA")
# Ignora pontos quase transparentes que sobraram na margem.
caixa = img.getchannel("A").point(lambda a: 255 if a > 100 else 0).getbbox()
desenho = img.crop(caixa)
lado = round(max(desenho.size) * 1.06)
quadro = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
quadro.paste(desenho, ((lado - desenho.width) // 2, (lado - desenho.height) // 2))

quadro.resize((256, 256), Image.LANCZOS).save(raiz.parent / "lara_search/tela/icone.png")
tamanhos = [16, 20, 24, 32, 40, 48, 64, 128, 256]
copias = [quadro.resize((n, n), Image.LANCZOS) for n in tamanhos]
copias[-1].save(raiz / "icone.ico", sizes=[(n, n) for n in tamanhos], append_images=copias[:-1])
quadro.resize((512, 512), Image.LANCZOS).save(raiz / "icone.icns")  # versão do Mac
