import os

from PIL import Image, ImageDraw, ImageFilter

SUMBER = os.path.join("static", "img", "moto77.jpeg")
HASIL = os.path.join("static", "img", "moto77.png")

# Seberapa mirip dengan putih sebuah piksel agar dianggap latar (0 = harus putih murni).
# Naikkan (misalnya 90) kalau masih ada sisa putih di tepi logo.
# Turunkan (misalnya 30) kalau bagian putih DI DALAM logo ikut terhapus.
TOLERANSI = 90

if not os.path.exists(SUMBER):
    raise SystemExit("File tidak ditemukan: " + SUMBER + "\nJalankan dari folder C:\\moto77.")

img = Image.open(SUMBER).convert("RGBA")
lebar, tinggi = img.size
px = img.load()
batas_putih = 255 - TOLERANSI // 3


def mirip_putih(p):
    return p[3] > 0 and p[0] >= batas_putih and p[1] >= batas_putih and p[2] >= batas_putih


# Titik awal: sepanjang keempat tepi gambar. Warna putih yang MENYENTUH tepi dianggap
# latar luar; putih yang terkurung di dalam garis logo tidak tersentuh sama sekali.
titik = []
for x in range(0, lebar, 4):
    titik += [(x, 0), (x, tinggi - 1)]
for y in range(0, tinggi, 4):
    titik += [(0, y), (lebar - 1, y)]

for t in titik:
    if mirip_putih(px[t]):
        ImageDraw.floodfill(img, t, (255, 255, 255, 0), thresh=TOLERANSI)

# Haluskan tepi: kikis 1 piksel (membuang sisa putih tipis akibat kompresi JPEG),
# lalu blur ringan supaya tepinya tidak bergerigi.
alfa = img.getchannel("A")
alfa = alfa.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.8))
img.putalpha(alfa)

# Potong ruang transparan berlebih di sekeliling logo
kotak = img.getchannel("A").point(lambda v: 255 if v > 10 else 0).getbbox()
if kotak:
    img = img.crop(kotak)

img.save(HASIL, "PNG", optimize=True)
print("Selesai:", HASIL, img.size)