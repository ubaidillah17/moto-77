import os
from urllib.parse import quote

from flask import Flask, render_template, abort
from database import get_db, init_db
from admin import bp as admin_bp, SQL_UNIT

app = Flask(__name__)

# Kunci rahasia untuk mengamankan sesi login.
# Untuk sekarang memakai kunci sementara. Saat deploy, kita akan mengisinya
# dengan kunci acak yang rahasia lewat pengaturan hosting.
app.secret_key = os.environ.get("SECRET_KEY", "kunci-sementara-hanya-untuk-lokal")
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # batas unggahan 8 MB

# ====== GANTI DENGAN NOMOR WHATSAPP TOKO ======
# Format: 62 + nomor tanpa angka 0 di depan, tanpa spasi dan tanpa tanda +
# Contoh: 0812-3456-7890 menjadi 6281234567890
NOMOR_WA = "6285731539901"
# ===============================================

# ====== DATA TOKO (ganti dengan data toko yang asli) ======
TOKO = {
    "nama": "Moto 77",
    "alamat": "Jl. Kis Mangunsarkoro, Tamansari, Kec. Bondowoso, Kabupaten Bondowoso, Jawa Timur 68216",
    "jam_buka": "Senin - minggu: 08.00 - 20.00",
    # Koordinat lokasi toko dari Google Maps. Angka di bawah hanya contoh (Monas, Jakarta).
    "lat": -7.922160957906961,
    "lng": 113.82671519735456,
}
# ==========================================================

# Membuat database saat aplikasi dijalankan
init_db()

# Memasang bagian admin
app.register_blueprint(admin_bp)


def buat_link_wa(pesan):
    """Membuat link WhatsApp dengan pesan yang sudah terisi."""
    return f"https://wa.me/{NOMOR_WA}?text={quote(pesan)}"


@app.context_processor
def sisipkan_data_umum():
    """Membuat fungsi/data ini bisa dipakai di semua template."""
    return {"nomor_wa": NOMOR_WA, "buat_link_wa": buat_link_wa, "toko": TOKO}


@app.template_filter("rupiah")
def rupiah(nilai):
    """Mengubah 8500000 menjadi 'Rp 8.500.000'."""
    return "Rp " + f"{nilai:,}".replace(",", ".")


@app.template_filter("tgl")
def tgl(nilai):
    """Mengubah 2026-12-11 menjadi 11-12-2026."""
    try:
        tahun, bulan, hari = nilai.split("-")
        return f"{hari}-{bulan}-{tahun}"
    except (ValueError, AttributeError):
        return nilai


@app.route("/")
def beranda():
    db = get_db()
    unit = db.execute(SQL_UNIT + " GROUP BY p.id").fetchall()
    db.close()

    # Unit unggulan: yang tersedia, utamakan yang punya foto, lalu yang terbaru. Maksimal 3.
    tersedia = [u for u in unit if u["stok"] > 0]
    tersedia.sort(key=lambda u: (not u["gambar"], -u["id"]))
    return render_template("index.html", unggulan=tersedia[:3])


@app.route("/katalog")
def katalog():
    db = get_db()
    unit = db.execute(SQL_UNIT + " GROUP BY p.id").fetchall()
    db.close()

    # Unit yang tersedia tampil di atas, yang SOLD di bawah.
    # Di tiap kelompok, unit terbaru lebih dulu.
    produk = sorted(unit, key=lambda u: (u["stok"] <= 0, -u["id"]))
    return render_template("katalog.html", produk=produk)


@app.route("/produk/<int:produk_id>")
def detail_produk(produk_id):
    db = get_db()
    p = db.execute(SQL_UNIT + " WHERE p.id = ? GROUP BY p.id", (produk_id,)).fetchone()
    db.close()

    if p is None:
        abort(404)  # produk tidak ditemukan

    if p["stok"] > 0:
        pesan = (
            f"Halo Moto 77, saya tertarik dengan {p['nama']} "
            f"({rupiah(p['harga'])}). Apakah masih tersedia?"
        )
    else:
        pesan = (
            f"Halo Moto 77, saya melihat {p['nama']} sudah sold. "
            f"Kapan unit ini tersedia lagi?"
        )
    return render_template("detail.html", p=p, link_wa=buat_link_wa(pesan))


@app.route("/tentang")
def tentang():
    return render_template("tentang.html")


@app.route("/kontak")
def kontak():
    return render_template("kontak.html")


@app.errorhandler(413)
def file_terlalu_besar(e):
    return ("<p>Ukuran file terlalu besar (maksimal 8 MB). "
            "<a href='javascript:history.back()'>Kembali</a></p>"), 413


if __name__ == "__main__":
    app.run(debug=True)