
import os
from PIL import Image, ImageDraw

SUMBER = os.path.join("static", "img", "Moto77.jpeg")
HASIL = os.path.join("static", "img", "moto77.png")

if not os.path.exists(SUMBER):
    raise SystemExit("File sumber tidak ditemukan!")

img = Image.open(SUMBER).convert("RGBA")

# Hapus background putih luar
ImageDraw.floodfill(
    img, (0, 0),
    (255, 255, 255, 0),
    thresh=30
)

# Hapus bagian putih di dalam kedua huruf O
TITIK_O = [
    (600, 635),
    (850, 635)
]

for titik in TITIK_O:
    ImageDraw.floodfill(
        img, titik,
        (255, 255, 255, 0),
        thresh=30
    )


# Bersihkan sisa titik putih dan abu-abu
px = img.load()

for y in range(img.height):
    for x in range(img.width):
        r, g, b, a = px[x, y]

        # Hapus piksel yang mendekati putih atau abu-abu terang
        if min(r, g, b) >= 210 and max(r, g, b) - min(r, g, b) <= 35:
            px[x, y] = (r, g, b, 0)


# Crop bagian transparan
kotak = img.getchannel("A").getbbox()

if kotak:
    img = img.crop(kotak)

img.save(HASIL, "PNG", optimize=True)

print("Berhasil:", HASIL, img.size)
