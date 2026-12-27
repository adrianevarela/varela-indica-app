"""Video limpo a partir da foto do produto: so foto, nome e preco, com um zoom lento.

Nada de selo, frase ou tela final: o link na bio fica na legenda e na narracao.
No Story, que nao tem legenda, entra uma faixa pequena com o link do produto.
"""
import os
import re
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONTES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fontes")
L, A, FPS = 1080, 1920, 30
FUNDO, ESCURO, SUAVE, ROSA = (250, 246, 244), (43, 27, 34), (140, 124, 130), (214, 20, 90)
CARTAO = (90, 300, 990, 1200)    # onde fica a foto
LARGURA_TEXTO = 860              # os botoes do Reels ficam na direita


def fonte(tam, peso="Bold"):
    return ImageFont.truetype(os.path.join(FONTES, f"Poppins-{peso}.ttf"), tam)


def centro(d, y, texto, f, cor):
    d.text((L / 2, y), texto, font=f, fill=cor, anchor="mm")


def limpar(texto):
    """Tira emojis e simbolos que a fonte nao tem, e pontuacao solta no fim."""
    texto = re.sub(r"[^\w\s$,.!+\-–/%&()]", "", texto or "")
    return re.sub(r"\s+", " ", texto).strip(" ,-–/&+(")


def em_linhas(texto, f, maximo=2):
    linhas, atual = [], ""
    for p in texto.split():
        if atual and f.getlength(f"{atual} {p}") > LARGURA_TEXTO:
            linhas.append(atual)
            atual = p
        else:
            atual = f"{atual} {p}".strip()
    return (linhas + [atual])[:maximo]


def faixa_link(numero, link):
    """Faixa do Story (tela inteira transparente): numero do produto na bio e link curto."""
    img = Image.new("RGBA", (L, A), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((190, 1520, 890, 1652 if link else 1600), 36, fill=(255, 255, 255, 240))
    centro(d, 1562, f"Link na bio: produto nº {numero}", fonte(36, "SemiBold"), ESCURO)
    if link:
        centro(d, 1612, link, fonte(32, "Medium"), ROSA)
    return img


def tela(produto, preco, antes):
    """Fundo com nome e preco, sem a foto."""
    img = Image.new("RGB", (L, A), FUNDO)
    sombra = Image.new("L", (L, A), 0)
    x0, y0, x1, y1 = CARTAO
    ImageDraw.Draw(sombra).rounded_rectangle((x0 + 10, y0 + 24, x1 - 10, y1 + 24), 48, fill=36)
    img.paste((90, 50, 60), (0, 0), sombra.filter(ImageFilter.GaussianBlur(30)))
    d = ImageDraw.Draw(img)
    y = y1 + 84
    f = fonte(48, "Medium")
    for linha in em_linhas(limpar(produto), f):
        centro(d, y, linha, f, ESCURO)
        y += 62
    if preco:
        f, fa = fonte(84), fonte(40, "Medium")
        y += 40
        if not antes:
            centro(d, y, preco, f, ROSA)
        else:                                        # preco antigo riscado, pequeno, ao lado do novo
            la, espaco = fa.getlength(antes), 32
            x = (L - la - espaco - f.getlength(preco)) / 2
            d.text((x, y + 6), antes, font=fa, fill=SUAVE, anchor="lm")
            d.line((x - 2, y + 8, x + la + 2, y + 8), fill=SUAVE, width=3)
            d.text((x + la + espaco, y), preco, font=f, fill=ROSA, anchor="lm")
    return img


def quadros(foto, produto, preco, antes, numero, total, story, link):
    foto = Image.open(foto).convert("RGB")
    lado = max(foto.size)
    quadrada = Image.new("RGB", (lado, lado), (255, 255, 255))
    quadrada.paste(foto, ((lado - foto.width) // 2, (lado - foto.height) // 2))
    base = tela(produto, preco, antes)
    if story:
        faixa = faixa_link(numero, link)
        base.paste(faixa, (0, 0), faixa)
    tam = CARTAO[2] - CARTAO[0]
    mascara = Image.new("L", (tam * 2, tam * 2), 0)
    ImageDraw.Draw(mascara).rounded_rectangle((0, 0, tam * 2 - 1, tam * 2 - 1), 96, fill=255)
    mascara = mascara.resize((tam, tam), Image.LANCZOS)
    n = round(total * FPS)
    for i in range(n):
        j = lado / (1 + 0.10 * i / n)                # um unico movimento: zoom lento de 10%
        b = (lado - j) / 2
        q = base.copy()
        q.paste(quadrada.resize((tam, tam), Image.BICUBIC, box=(b, b, b + j, b + j)), CARTAO[:2], mascara)
        yield q


def montar(foto, saida, produto, preco, antes, numero, total, story=False, link="", audio=None):
    """Grava o MP4 1080x1920. 'audio' e um video de onde copiar o som; sem ele, sai com som mudo."""
    som = ["-i", audio] if audio else ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    with tempfile.TemporaryFile() as erros:
        p = subprocess.Popen(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
             "-s", f"{L}x{A}", "-r", str(FPS), "-i", "-", *som, "-map", "0:v", "-map", "1:a", "-t", f"{total:.2f}",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
             "-c:a", *(["copy"] if audio else ["aac"]), "-movflags", "+faststart", saida],
            stdin=subprocess.PIPE, stderr=erros)
        try:
            for q in quadros(foto, produto, preco, antes, numero, total, story, link):
                p.stdin.write(q.tobytes())
            p.stdin.close()
        except BrokenPipeError:
            pass
        except BaseException:
            p.kill()
            p.wait()
            raise
        if p.wait() != 0:
            erros.seek(0)
            raise RuntimeError(erros.read().decode(errors="replace")[-500:])
