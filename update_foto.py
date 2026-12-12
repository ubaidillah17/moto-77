from database import get_db

# Kiri: nama produk (harus sama persis dengan di database)
# Kanan: nama file foto di folder static/img
FOTO = {
    "Moto 77 City": "moto77-city.jpg",
    "Moto 77 Urban": "moto77-urban.jpg",
    "Moto 77 Max": "moto77-max.jpg",
}

db = get_db()
for nama, file in FOTO.items():
    db.execute("UPDATE produk SET gambar = ? WHERE nama = ?", (file, nama))
db.commit()
db.close()
print("Selesai, foto produk sudah dihubungkan.")