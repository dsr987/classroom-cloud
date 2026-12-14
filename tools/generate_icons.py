from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
ASSETS.mkdir(exist_ok=True)
OUT = ASSETS / "classroom-cloud.ico"


def make_icon(size: int) -> Image.Image:
    scale = size / 256
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    def box(values):
        return tuple(round(v * scale) for v in values)

    # Blue rounded-square background with a simple diagonal gradient.
    x0, y0, x1, y1 = box((5, 5, 251, 251))
    for y in range(y0, y1):
        for x in range(x0, x1):
            t = ((x / max(1, size - 1)) + (y / max(1, size - 1))) / 2
            color = (int(18 - 8*t), int(178 - 145*t), int(240 - 75*t), 255)
            draw.point((x, y), fill=color)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box((5, 5, 251, 251)), radius=round(48*scale), fill=255)
    image.putalpha(mask)
    draw = ImageDraw.Draw(image)

    # White cloud, built from overlapping rounded shapes.
    cloud = (245, 249, 255, 255)
    draw.ellipse(box((48, 91, 145, 190)), fill=cloud)
    draw.ellipse(box((91, 55, 195, 190)), fill=cloud)
    draw.ellipse(box((151, 92, 224, 185)), fill=cloud)
    draw.rounded_rectangle(box((48, 119, 222, 190)), radius=round(35*scale), fill=cloud)

    # Graduation cap and tassel.
    navy = (5, 39, 93, 255)
    draw.polygon([box((70, 116)), box((129, 88)), box((188, 116)), box((129, 143))], fill=navy)
    draw.polygon([box((91, 132)), box((129, 147)), box((168, 132)), box((168, 155)), box((129, 171)), box((91, 155))], fill=navy)
    draw.line([box((188, 116)), box((188, 159))], fill=navy, width=max(1, round(3*scale)))
    draw.ellipse(box((184, 156, 192, 164)), fill=navy)
    draw.polygon([box((188, 162)), box((182, 180)), box((194, 180))], fill=navy)

    # Small icon sizes omit the wordmark so the symbol remains legible.
    if size >= 128:
        try:
            font = ImageFont.truetype("arialbd.ttf", round(24*scale))
        except OSError:
            font = ImageFont.load_default()
        draw.text((size/2, 211*scale), "Classroom", font=font, anchor="mm", fill="white", stroke_width=0)
        if size >= 192:
            draw.text((size/2, 235*scale), "Cloud", font=font, anchor="mm", fill=(145, 235, 255, 255), stroke_width=0)
    return image


base = make_icon(256)
base.save(OUT, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print(f"Generated {OUT}")
