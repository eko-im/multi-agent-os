#!/usr/bin/env python3
"""Template permanente: cartoes visuais acessiveis (idoso + surdo).

Padrao (skill cartoes-visuais-acessiveis v1.0.0):
  1 card = 1 tarefa | max. 3 cards/bloco | letra muito grande |
  alto contraste | 1 icone simples | numeracao "Tarefa N de M" |
  sem link clicavel (anti-golpe) | sem dado pessoal no card.
Cor da faixa: verde = fazer, vermelho = NAO fazer, azul = atencao/ouvir.

Uso: editar CARDS (exemplos genericos abaixo, sem dado pessoal) e rodar.
Saida: PNG 1080x1350 no diretorio do script. Requer Pillow + DejaVu Sans.
"""
from PIL import Image, ImageDraw, ImageFont
import os

OUT = os.path.dirname(os.path.abspath(__file__))
B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
RODAPE = "Um passo de cada vez"

# Exemplos genericos — substituir pelo bloco real (max. 3).
CARDS = [
    dict(cor=(0, 90, 40), icone="☎", titulo="LIGAR\nPARA O SERVIÇO",
         linhas=["0800 000 0000", "", "Com uma pessoa", "de confiança ao lado",
                 "", "Pedir:", "✓ resolver o problema",
                 "✓ número do protocolo"]),
    dict(cor=(170, 0, 0), icone="✋", titulo="NÃO PAGAR\nNADA",
         linhas=["Não renegociar", "", "Não clicar", "em link nenhum", "",
                 "Não pagar nada", "", "Guardar a foto", "do documento"]),
    dict(cor=(0, 60, 140), icone="👂", titulo="NÚMERO\nDESCONHECIDO?",
         linhas=["Atender com uma", "pessoa de confiança", "ao lado", "",
                 "Só ouvir", "", "NUNCA passar:", "✗ senha", "✗ código", "",
                 "Depois me contar"]),
]


def wrap_center(d, txt, font, y, fill, W):
    for line in txt.split("\n"):
        w = d.textlength(line, font=font)
        d.text(((W - w) / 2, y), line, font=font, fill=fill)
        y += font.size + 14
    return y


def render(cards, out_dir=OUT):
    assert 1 <= len(cards) <= 3, "maximo 3 cards por bloco"
    paths = []
    for i, c in enumerate(cards, 1):
        W, H = 1080, 1350
        img = Image.new("RGB", (W, H), (255, 255, 255))
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, W, 190], fill=c["cor"])
        f = ImageFont.truetype(B, 72)
        d.text((50, 55), f"Tarefa {i} de {len(cards)}", font=f,
               fill=(255, 255, 255))
        fi = ImageFont.truetype(R, 110)
        d.text((W - 190, 35), c["icone"], font=fi, fill=(255, 255, 255))
        y = wrap_center(d, c["titulo"], ImageFont.truetype(B, 96), 240,
                        (0, 0, 0), W) + 30
        d.line([(120, y), (W - 120, y)], fill=c["cor"], width=8)
        y += 50
        for line in c["linhas"]:
            if not line:
                y += 28
                continue
            big = line.startswith("0800")
            font = ImageFont.truetype(B, 84 if big else 54)
            col = c["cor"] if big else (0, 0, 0)
            y = wrap_center(d, line, font, y, col, W) + 6
        d.rectangle([0, H - 110, W, H], fill=c["cor"])
        ft = ImageFont.truetype(B, 44)
        d.text(((W - d.textlength(RODAPE, font=ft)) / 2, H - 82), RODAPE,
               font=ft, fill=(255, 255, 255))
        p = os.path.join(out_dir, f"card-{i}-de-{len(cards)}.png")
        img.save(p)
        paths.append(p)
        print(p)
    return paths


if __name__ == "__main__":
    render(CARDS)
