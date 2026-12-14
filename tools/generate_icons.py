from pathlib import Path
import cairosvg
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SVG = ROOT / "server" / "static" / "favicon.svg"
ASSETS = ROOT / "assets"
ASSETS.mkdir(exist_ok=True)
PNG = ASSETS / "classroom-cloud-256.png"
ICO = ASSETS / "classroom-cloud.ico"

cairosvg.svg2png(url=str(SVG), write_to=str(PNG), output_width=256, output_height=256)
image = Image.open(PNG).convert("RGBA")
image.save(ICO, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print(f"Generated {ICO}")
