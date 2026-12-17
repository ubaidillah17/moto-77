import os
from database import foto_url, satu_unit, semua_unit
from datetime import timedelta
from urllib.parse import quote

from flask import Flask, abort, render_template, request
from httpx import HTTPError
from postgrest import APIError

from admin import bp as admin_bp
from database import DAFTAR_MEREK, foto_url, satu_unit, semua_unit

app = Flask(__name__)

# Kunci rahasia untuk mengamankan sesi login. Diisi lewat file .env (jangan ditulis di sini).
app.secret_key = os.environ.get("SECRET_KEY", "")
if len(app.secret_key) < 32:
    raise RuntimeError(
        "SECRET_KEY di file .env belum diisi atau terlalu pendek (minimal 32 karakter). "
        "Buat dengan: python -c \"import secrets; print(secrets.token_hex(32))\""
    )

app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
# Di server (HTTPS), isi COOKIE_AMAN=1 pada pengaturan hosting agar cookie login hanya lewat HTTPS
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("COOKIE_AMAN") == "1"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=12)  # login otomatis berakhir
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # batas unggahan 8 MB

# Nomor WhatsApp toko, diisi di file .env. Format: 62 + nomor tanpa angka 0 di depan,
# tanpa spasi dan tanpa tanda +. Contoh: 0812-3456-7890 menjadi 6281234567890
NOMOR_WA = os.environ.get("NOMOR_WA", "6285731539901").strip()
DAFTAR_MEREK = [
    "Uwinfly",
    "Pacific",
    "GODA",
    "Agathos",
    "Semoli",
    "Exotic",
]
# ====== DATA TOKO (ganti dengan data toko yang asli) ======
TOKO = {
    "nama": "Moto 77",
    "alamat": "Jl. Kis Mangunsarkoro, Tamansari, Kec. Bondowoso, Kabupaten Bondowoso, Jawa Timur 68216, Bondowoso",
    "jam_buka": "Senin - Minggu: 08.00 - 20.00",
    # Koordinat lokasi toko dari Google Maps. Angka di bawah hanya contoh (Monas, Jakarta).
    "lat": -7.922698448554579,
    "lng": 113.82691509541111
}
# ==========================================================

# Memasang bagian admin
app.register_blueprint(admin_bp)


def buat_link_wa(pesan):
    """Membuat link WhatsApp dengan pesan yang sudah terisi."""
    return f"https://wa.me/{NOMOR_WA}?text={quote(pesan)}"


@app.context_processor
def sisipkan_data_umum():
    """Membuat fungsi/data ini bisa dipakai di semua template."""
    return {"nomor_wa": NOMOR_WA, "buat_link_wa": buat_link_wa, "toko": TOKO, "daftar_merek": DAFTAR_MEREK}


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


app.add_template_filter(foto_url, "foto_url")


def cari_gambar_statis(nama_dasar):
    """Mencari file static/img/<nama_dasar>.<ekstensi>. Mengembalikan nama file, atau None."""
    folder = os.path.join(app.static_folder, "img")
    for ekstensi in ("webp", "jpg", "jpeg", "png", "avif"):
        nama = nama_dasar + "." + ekstensi
        if os.path.isfile(os.path.join(folder, nama)):
            return nama
    return None


@app.route("/")
def beranda():
    # Unit untuk beranda: yang tersedia, utamakan yang punya foto, lalu yang terbaru. Maksimal 6.
    tersedia = [u for u in semua_unit() if u["stok"] > 0]
    tersedia.sort(key=lambda u: (not u["gambar"], -u["id"]))
    return render_template(
        "index.html",
        unggulan=tersedia[:6],
        latar_landscape=cari_gambar_statis("latar_landscape"),
        latar_potrait=cari_gambar_statis("latar_potrait"),
    )


DAFTAR_MEREK = [
    "Uwinfly",
    "Pacific",
    "GODA",
    "Agathos",
    "Semoli",
    "Exotic",
]

@app.route("/katalog")
def katalog():
    unit = semua_unit()

    # Filter merek dari alamat, misalnya /katalog?merek=Pacific. Nilai yang tidak dikenal diabaikan.
    pilih = request.args.get("merek", "")
    if pilih not in DAFTAR_MEREK:
        pilih = ""

    # Di tiap merek: unit yang tersedia di atas, yang SOLD di bawah, lalu yang terbaru dulu.
    urutan = lambda u: (u["stok"] <= 0, -u["id"])

    if pilih:
        isi = sorted([u for u in unit if u["merek"] == pilih], key=urutan)
        kelompok = [(pilih, isi)] if isi else []
    else:
        kelompok = []
        for merek in DAFTAR_MEREK:
            isi = sorted([u for u in unit if u["merek"] == merek], key=urutan)
            if isi:
                kelompok.append((merek, isi))
        lainnya = sorted([u for u in unit if u["merek"] not in DAFTAR_MEREK], key=urutan)
        if lainnya:
            kelompok.append(("Lainnya", lainnya))

    # Tombol filter: hanya merek yang punya unit
    chip = [(m, sum(1 for u in unit if u["merek"] == m)) for m in DAFTAR_MEREK]
    chip = [(m, n) for m, n in chip if n]

    return render_template("katalog.html", kelompok=kelompok, chip=chip, pilih=pilih, total=len(unit))


@app.route("/produk/<int:produk_id>")
def detail_produk(produk_id):
    p = satu_unit(produk_id)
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


@app.errorhandler(APIError)
@app.errorhandler(HTTPError)
def database_bermasalah(e):
    app.logger.exception("Supabase bermasalah")
    return ("<p>Layanan sedang bermasalah. Silakan coba lagi beberapa saat lagi. "
            "<a href='/'>Kembali ke beranda</a></p>"), 503


if __name__ == "__main__":
    app.run()