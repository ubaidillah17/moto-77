import hmac
import os
import secrets
import time
import warnings
from functools import wraps
from datetime import date, datetime, timedelta

from flask import (Blueprint, render_template, request, redirect,url_for, session, flash, abort, send_file)
from PIL import Image, ImageOps
from werkzeug.security import check_password_hash

from database import BASE_DIR, WIB, get_db, hari_ini
from laporan import buat_laporan

# Tolak gambar dengan jumlah piksel yang tidak masuk akal (gambar "bom")
Image.MAX_IMAGE_PIXELS = 30_000_000
warnings.simplefilter("error", Image.DecompressionBombWarning)

# Semua alamat di file ini diawali /admin
bp = Blueprint("admin", __name__, url_prefix="/admin")

FOLDER_FOTO = os.path.join(BASE_DIR, "static", "img")
os.makedirs(FOLDER_FOTO, exist_ok=True)
FORMAT_DIIZINKAN = {"JPEG", "PNG", "WEBP"}

# Query: data unit + stok yang dihitung dari tabel mutasi
SQL_UNIT = """
    SELECT p.*,
           COALESCE(SUM(CASE m.jenis WHEN 'masuk' THEN m.jumlah
                                     WHEN 'keluar' THEN -m.jumlah END), 0) AS stok
    FROM produk p
    LEFT JOIN mutasi m ON m.produk_id = p.id
"""


# ---------- Penjaga: hanya admin yang sudah login ----------
def login_required(view):
    @wraps(view)
    def dibungkus(*args, **kwargs):
        if "admin_id" not in session:
            return redirect(url_for("admin.login"))
        return view(*args, **kwargs)
    return dibungkus


# ---------- Perlindungan CSRF ----------
@bp.before_request
def cek_csrf():
    if request.method == "POST":
        token_form = request.form.get("csrf_token", "")
        token_sesi = session.get("csrf_token", "")
        if not token_sesi or not hmac.compare_digest(
                token_form.encode(), token_sesi.encode()):
            abort(400)


@bp.app_context_processor
def sisipkan_csrf():
    def csrf_token():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_hex(16)
        return session["csrf_token"]
    return {"csrf_token": csrf_token}


# ---------- Fungsi bantu: foto ----------
def simpan_foto(berkas):
    """Memeriksa, mengecilkan, lalu menyimpan foto.
    Mengembalikan nama file baru, atau None kalau file bukan gambar yang valid."""
    try:
        img = Image.open(berkas.stream)
        if img.format not in FORMAT_DIIZINKAN:
            return None
        img.load()  # membaca seluruh gambar; error kalau file rusak
    except Exception:
        return None

    img = ImageOps.exif_transpose(img)  # luruskan orientasi foto dari HP

    # Ubah ke RGB (latar putih untuk gambar transparan). Ini juga membuang data EXIF/GPS.
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        latar = Image.new("RGB", img.size, (255, 255, 255))
        latar.paste(img, mask=img.split()[3])
        img = latar
    else:
        img = img.convert("RGB")

    img.thumbnail((1200, 1200))  # sisi terpanjang maksimal 1200 piksel

    # Nama file dibuat acak, nama asli dari pengunggah tidak dipakai sama sekali
    nama = "unit-" + secrets.token_hex(8) + ".jpg"
    img.save(os.path.join(FOLDER_FOTO, nama), "JPEG", quality=85, optimize=True)
    return nama


def hapus_foto(nama):
    """Menghapus file foto hasil unggahan (hanya file berawalan 'unit-')."""
    if not nama:
        return
    nama = os.path.basename(nama)
    if nama.startswith("unit-"):
        try:
            os.remove(os.path.join(FOLDER_FOTO, nama))
        except OSError:
            pass


# ---------- Fungsi bantu: form ----------
def angka(teks, minimum, maksimum):
    """Mengubah teks menjadi bilangan bulat; None kalau tidak valid."""
    teks = (teks or "").strip()
    if not (teks.isascii() and teks.isdigit()):
        return None
    nilai = int(teks)
    return nilai if minimum <= nilai <= maksimum else None


def baca_form(form):
    """Membaca dan memeriksa isian form unit. Mengembalikan (data, daftar_galat)."""
    galat = []

    nama = form.get("nama", "").strip()
    if not nama or len(nama) > 100:
        galat.append("Nama unit wajib diisi (maksimal 100 karakter).")

    harga = angka(form.get("harga"), 1, 1_000_000_000)
    if harga is None:
        galat.append("Harga harus angka bulat lebih dari 0, tanpa titik atau koma.")

    baterai = form.get("baterai", "").strip()
    if not baterai or len(baterai) > 50:
        galat.append("Baterai wajib diisi (maksimal 50 karakter).")

    motor = form.get("motor", "").strip()
    if not motor or len(motor) > 50:
        galat.append("Motor wajib diisi (maksimal 50 karakter).")

    jarak = angka(form.get("jarak_tempuh"), 1, 10000)
    if jarak is None:
        galat.append("Jarak tempuh harus angka bulat (km), minimal 1.")

    kecepatan = angka(form.get("kecepatan_maks"), 1, 500)
    if kecepatan is None:
        galat.append("Kecepatan maksimal harus angka bulat (km/jam), minimal 1.")

    deskripsi = form.get("deskripsi", "").strip()
    if len(deskripsi) > 1000:
        galat.append("Deskripsi terlalu panjang (maksimal 1000 karakter).")

    data = {
        "nama": nama, "harga": harga, "deskripsi": deskripsi,
        "baterai": baterai, "motor": motor,
        "jarak_tempuh": jarak, "kecepatan_maks": kecepatan,
    }
    return data, galat


# ---------- Halaman: login, logout, dashboard ----------
@bp.route("/login", methods=["GET", "POST"])
def login():
    if "admin_id" in session:
        return redirect(url_for("admin.dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        db = get_db()
        admin = db.execute(
            "SELECT * FROM admin WHERE username = ?", (username,)
        ).fetchone()
        db.close()

        if admin and check_password_hash(admin["password_hash"], password):
            session.clear()
            session["admin_id"] = admin["id"]
            session["admin_username"] = admin["username"]
            return redirect(url_for("admin.dashboard"))

        time.sleep(1)  # memperlambat tebak-tebakan password
        flash("Username atau password salah.", "error")

    return render_template("admin/login.html")


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("admin.login"))


# ---------- Dashboard: ringkasan dan grafik ----------
BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
         "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]

DAFTAR_RENTANG = {
    "7": "7 hari terakhir",
    "30": "30 hari terakhir",
    "12bulan": "12 bulan terakhir",
}


def batas_rentang(kode):
    """Mengubah kode rentang menjadi (tanggal_awal, tanggal_akhir, per)."""
    akhir = date.fromisoformat(hari_ini())
    if kode == "30":
        return akhir - timedelta(days=29), akhir, "hari"
    if kode == "12bulan":
        tahun, bulan = akhir.year, akhir.month - 11
        if bulan < 1:
            bulan += 12
            tahun -= 1
        return date(tahun, bulan, 1), akhir, "bulan"
    return akhir - timedelta(days=6), akhir, "hari"


def deret_waktu(db, awal, akhir, per):
    """Menghitung unit masuk, unit terjual, dan pemasukan per hari atau per bulan."""
    # Daftar semua periode, termasuk yang kosong, supaya grafik tidak bolong
    kunci = []
    if per == "hari":
        d = awal
        while d <= akhir:
            kunci.append(d.isoformat())
            d += timedelta(days=1)
    else:
        tahun, bulan = awal.year, awal.month
        while (tahun, bulan) <= (akhir.year, akhir.month):
            kunci.append(f"{tahun:04d}-{bulan:02d}")
            bulan += 1
            if bulan == 13:
                bulan = 1
                tahun += 1

    # Tanggal disimpan sebagai 2026-12-11. Untuk per bulan, ambil 7 karakter pertama (2026-12).
    panjang = 10 if per == "hari" else 7
    baris = db.execute(f"""
        SELECT substr(tanggal, 1, {panjang}) AS periode, jenis,
               SUM(jumlah) AS unit,
               SUM(jumlah * COALESCE(harga_satuan, 0)) AS uang
        FROM mutasi
        WHERE tanggal BETWEEN ? AND ?
        GROUP BY periode, jenis
    """, (awal.isoformat(), akhir.isoformat())).fetchall()

    masuk = {k: 0 for k in kunci}
    keluar = {k: 0 for k in kunci}
    uang = {k: 0 for k in kunci}
    for b in baris:
        if b["periode"] not in masuk:
            continue
        if b["jenis"] == "masuk":
            masuk[b["periode"]] = b["unit"]
        else:
            keluar[b["periode"]] = b["unit"]
            uang[b["periode"]] = b["uang"]

    if per == "hari":
        label = [k[8:10] + "/" + k[5:7] for k in kunci]
    else:
        label = [BULAN[int(k[5:7]) - 1] + " " + k[0:4] for k in kunci]

    return {
        "label": label,
        "masuk": [masuk[k] for k in kunci],
        "keluar": [keluar[k] for k in kunci],
        "pemasukan": [uang[k] for k in kunci],
        "total_masuk": sum(masuk.values()),
        "total_keluar": sum(keluar.values()),
        "total_pemasukan": sum(uang.values()),
    }


@bp.route("/")
@login_required
def dashboard():
    rentang = request.args.get("rentang", "7")
    if rentang not in DAFTAR_RENTANG:
        rentang = "7"

    db = get_db()
    unit = db.execute(SQL_UNIT + " GROUP BY p.id").fetchall()
    awal, akhir, per = batas_rentang(rentang)
    grafik = deret_waktu(db, awal, akhir, per)
    db.close()

    return render_template(
        "admin/dashboard.html",
        total_model=len(unit),
        total_stok=sum(u["stok"] for u in unit),
        model_sold=sum(1 for u in unit if u["stok"] <= 0),
        grafik=grafik,
        rentang=rentang,
        daftar_rentang=DAFTAR_RENTANG,
    )


# ---------- Halaman: kelola unit ----------
@bp.route("/unit")
@login_required
def daftar_unit():
    db = get_db()
    unit = db.execute(SQL_UNIT + " GROUP BY p.id ORDER BY p.id DESC").fetchall()
    db.close()
    return render_template("admin/unit_daftar.html", unit=unit)


@bp.route("/unit/tambah", methods=["GET", "POST"])
@login_required
def tambah_unit():
    if request.method == "POST":
        data, galat = baca_form(request.form)

        stok_awal = angka(request.form.get("stok_awal") or "0", 0, 10000)
        if stok_awal is None:
            galat.append("Stok awal harus angka bulat, 0 atau lebih.")

        nama_foto = ""
        berkas = request.files.get("foto")
        if berkas and berkas.filename and not galat:
            nama_foto = simpan_foto(berkas)
            if nama_foto is None:
                nama_foto = ""
                galat.append("Foto tidak valid. Gunakan file JPG, PNG, atau WEBP yang tidak rusak.")

        if galat:
            for g in galat:
                flash(g, "error")
            return render_template("admin/unit_form.html", p=None,
                                   isian=request.form, judul="Tambah Unit")

        db = get_db()
        cur = db.execute("""
            INSERT INTO produk
            (nama, harga, deskripsi, baterai, motor, jarak_tempuh, kecepatan_maks, gambar)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (data["nama"], data["harga"], data["deskripsi"], data["baterai"],
              data["motor"], data["jarak_tempuh"], data["kecepatan_maks"], nama_foto))

        if stok_awal > 0:
            db.execute("""
                INSERT INTO mutasi (produk_id, jenis, jumlah, tanggal, catatan)
                VALUES (?, 'masuk', ?, ?, 'Stok awal')
            """, (cur.lastrowid, stok_awal, hari_ini()))

        db.commit()
        db.close()
        flash("Unit '" + data["nama"] + "' berhasil ditambahkan.", "sukses")
        return redirect(url_for("admin.daftar_unit"))

    return render_template("admin/unit_form.html", p=None, isian={},
                           judul="Tambah Unit")


@bp.route("/unit/<int:unit_id>/edit", methods=["GET", "POST"])
@login_required
def edit_unit(unit_id):
    db = get_db()
    p = db.execute(SQL_UNIT + " WHERE p.id = ? GROUP BY p.id", (unit_id,)).fetchone()
    if p is None:
        db.close()
        abort(404)

    if request.method == "POST":
        data, galat = baca_form(request.form)

        foto_baru = None
        berkas = request.files.get("foto")
        if berkas and berkas.filename and not galat:
            foto_baru = simpan_foto(berkas)
            if foto_baru is None:
                galat.append("Foto tidak valid. Gunakan file JPG, PNG, atau WEBP yang tidak rusak.")

        if galat:
            db.close()
            for g in galat:
                flash(g, "error")
            return render_template("admin/unit_form.html", p=p,
                                   isian=request.form, judul="Edit Unit")

        gambar = foto_baru or p["gambar"]
        db.execute("""
            UPDATE produk
            SET nama = ?, harga = ?, deskripsi = ?, baterai = ?, motor = ?,
                jarak_tempuh = ?, kecepatan_maks = ?, gambar = ?
            WHERE id = ?
        """, (data["nama"], data["harga"], data["deskripsi"], data["baterai"],
              data["motor"], data["jarak_tempuh"], data["kecepatan_maks"],
              gambar, unit_id))
        db.commit()
        db.close()

        if foto_baru:
            hapus_foto(p["gambar"])  # buang foto lama yang sudah diganti

        flash("Unit '" + data["nama"] + "' berhasil diperbarui.", "sukses")
        return redirect(url_for("admin.daftar_unit"))

    db.close()
    return render_template("admin/unit_form.html", p=p, isian=p, judul="Edit Unit")


@bp.route("/unit/<int:unit_id>/hapus", methods=["POST"])
@login_required
def hapus_unit(unit_id):
    db = get_db()
    p = db.execute("SELECT * FROM produk WHERE id = ?", (unit_id,)).fetchone()
    if p is None:
        db.close()
        abort(404)

    terjual = db.execute(
        "SELECT COUNT(*) FROM mutasi WHERE produk_id = ? AND jenis = 'keluar'",
        (unit_id,)
    ).fetchone()[0]

    if terjual:
        db.close()
        flash("Unit ini sudah punya riwayat penjualan, jadi tidak bisa dihapus "
              "supaya laporan tetap akurat.", "error")
        return redirect(url_for("admin.daftar_unit"))

    db.execute("DELETE FROM mutasi WHERE produk_id = ?", (unit_id,))
    db.execute("DELETE FROM produk WHERE id = ?", (unit_id,))
    db.commit()
    db.close()

    hapus_foto(p["gambar"])
    flash("Unit '" + p["nama"] + "' sudah dihapus.", "sukses")
    return redirect(url_for("admin.daftar_unit"))

# ---------- Stok: penjualan dan restock ----------
def baca_tanggal(teks):
    """Memeriksa tanggal (format 2026-12-11). None kalau tidak valid atau di masa depan."""
    try:
        d = datetime.strptime((teks or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        return None
    if d.year < 2020 or d.isoformat() > hari_ini():
        return None
    return d.isoformat()


def ambil_unit(db, unit_id):
    """Mengambil satu unit beserta stoknya; 404 kalau tidak ada."""
    p = db.execute(SQL_UNIT + " WHERE p.id = ? GROUP BY p.id", (unit_id,)).fetchone()
    if p is None:
        db.close()
        abort(404)
    return p


@bp.route("/unit/<int:unit_id>/stok")
@login_required
def stok_unit(unit_id):
    db = get_db()
    p = ambil_unit(db, unit_id)
    riwayat = db.execute("""
        SELECT * FROM mutasi WHERE produk_id = ?
        ORDER BY tanggal DESC, id DESC LIMIT 30
    """, (unit_id,)).fetchall()
    db.close()
    return render_template("admin/unit_stok.html", p=p, riwayat=riwayat,
                           tanggal_default=hari_ini())


@bp.route("/unit/<int:unit_id>/jual", methods=["POST"])
@login_required
def catat_penjualan(unit_id):
    db = get_db()
    p = ambil_unit(db, unit_id)

    jumlah = angka(request.form.get("jumlah"), 1, 10000)
    harga = angka(request.form.get("harga"), 1, 1_000_000_000)
    tanggal = baca_tanggal(request.form.get("tanggal"))
    catatan = request.form.get("catatan", "").strip()[:200]

    galat = []
    if jumlah is None:
        galat.append("Jumlah terjual harus angka bulat, minimal 1.")
    elif jumlah > p["stok"]:
        galat.append("Jumlah melebihi stok. Stok tersedia: " + str(p["stok"]) + " unit.")
    if harga is None:
        galat.append("Harga jual harus angka bulat lebih dari 0, tanpa titik atau koma.")
    if tanggal is None:
        galat.append("Tanggal tidak valid (tidak boleh di masa depan).")

    if galat:
        db.close()
        for g in galat:
            flash(g, "error")
        return redirect(url_for("admin.stok_unit", unit_id=unit_id))

    db.execute("""
        INSERT INTO mutasi (produk_id, jenis, jumlah, harga_satuan, tanggal, catatan)
        VALUES (?, 'keluar', ?, ?, ?, ?)
    """, (unit_id, jumlah, harga, tanggal, catatan))
    db.commit()
    db.close()

    sisa = p["stok"] - jumlah
    pesan = "Penjualan tercatat. Sisa stok: " + str(sisa) + " unit."
    if sisa == 0:
        pesan += " Unit ini sekarang berstatus SOLD di katalog."
    flash(pesan, "sukses")
    return redirect(url_for("admin.stok_unit", unit_id=unit_id))


@bp.route("/unit/<int:unit_id>/restock", methods=["POST"])
@login_required
def catat_restock(unit_id):
    db = get_db()
    p = ambil_unit(db, unit_id)

    jumlah = angka(request.form.get("jumlah"), 1, 10000)
    tanggal = baca_tanggal(request.form.get("tanggal"))
    catatan = request.form.get("catatan", "").strip()[:200]

    galat = []
    if jumlah is None:
        galat.append("Jumlah restock harus angka bulat, minimal 1.")
    if tanggal is None:
        galat.append("Tanggal tidak valid (tidak boleh di masa depan).")

    if galat:
        db.close()
        for g in galat:
            flash(g, "error")
        return redirect(url_for("admin.stok_unit", unit_id=unit_id))

    db.execute("""
        INSERT INTO mutasi (produk_id, jenis, jumlah, tanggal, catatan)
        VALUES (?, 'masuk', ?, ?, ?)
    """, (unit_id, jumlah, tanggal, catatan))
    db.commit()
    db.close()

    flash("Restock tercatat. Stok sekarang: " + str(p["stok"] + jumlah) + " unit.", "sukses")
    return redirect(url_for("admin.stok_unit", unit_id=unit_id))


@bp.route("/mutasi/<int:mutasi_id>/hapus", methods=["POST"])
@login_required
def hapus_mutasi(mutasi_id):
    """Membatalkan satu catatan (misalnya salah input)."""
    db = get_db()
    m = db.execute("SELECT * FROM mutasi WHERE id = ?", (mutasi_id,)).fetchone()
    if m is None:
        db.close()
        abort(404)

    p = ambil_unit(db, m["produk_id"])

    if m["jenis"] == "masuk" and p["stok"] - m["jumlah"] < 0:
        db.close()
        flash("Catatan restock ini tidak bisa dihapus karena stok akan menjadi minus "
              "(unit dari catatan ini sudah terjual).", "error")
        return redirect(url_for("admin.stok_unit", unit_id=m["produk_id"]))

    db.execute("DELETE FROM mutasi WHERE id = ?", (mutasi_id,))
    db.commit()
    db.close()

    flash("Catatan dihapus. Stok disesuaikan otomatis.", "sukses")
    return redirect(url_for("admin.stok_unit", unit_id=m["produk_id"]))

# ---------- Laporan PDF ----------
@bp.route("/laporan")
@login_required
def laporan():
    hari = date.fromisoformat(hari_ini())
    awal_bulan_ini = hari.replace(day=1)
    akhir_bulan_lalu = awal_bulan_ini - timedelta(days=1)
    awal_bulan_lalu = akhir_bulan_lalu.replace(day=1)

    pintasan = [
        ("Bulan ini", awal_bulan_ini.isoformat(), hari.isoformat()),
        ("Bulan lalu", awal_bulan_lalu.isoformat(), akhir_bulan_lalu.isoformat()),
        ("30 hari terakhir", (hari - timedelta(days=29)).isoformat(), hari.isoformat()),
    ]
    return render_template("admin/laporan.html", awal=awal_bulan_ini.isoformat(),
                           akhir=hari.isoformat(), pintasan=pintasan)


@bp.route("/laporan/pdf")
@login_required
def unduh_laporan():
    try:
        awal = date.fromisoformat(request.args.get("awal", ""))
        akhir = date.fromisoformat(request.args.get("akhir", ""))
    except ValueError:
        flash("Tanggal tidak valid. Pilih tanggal awal dan tanggal akhir.", "error")
        return redirect(url_for("admin.laporan"))

    hari = date.fromisoformat(hari_ini())
    galat = None
    if awal > akhir:
        galat = "Tanggal awal tidak boleh lebih besar dari tanggal akhir."
    elif akhir > hari:
        galat = "Tanggal akhir tidak boleh di masa depan."
    elif (akhir - awal).days > 366:
        galat = "Rentang laporan maksimal 1 tahun."
    if galat:
        flash(galat, "error")
        return redirect(url_for("admin.laporan"))

    a, b = awal.isoformat(), akhir.isoformat()
    db = get_db()

    penjualan = db.execute("""
        SELECT m.tanggal, p.nama, m.jumlah, m.harga_satuan AS harga,
               m.jumlah * m.harga_satuan AS total, m.catatan
        FROM mutasi m JOIN produk p ON p.id = m.produk_id
        WHERE m.jenis = 'keluar' AND m.tanggal BETWEEN ? AND ?
        ORDER BY m.tanggal, m.id
    """, (a, b)).fetchall()

    if len(penjualan) > 2000:
        db.close()
        flash("Transaksi pada rentang ini terlalu banyak. Pilih rentang yang lebih pendek.", "error")
        return redirect(url_for("admin.laporan"))

    terlaris = db.execute("""
        SELECT p.nama, SUM(m.jumlah) AS jumlah, SUM(m.jumlah * m.harga_satuan) AS pemasukan
        FROM mutasi m JOIN produk p ON p.id = m.produk_id
        WHERE m.jenis = 'keluar' AND m.tanggal BETWEEN ? AND ?
        GROUP BY p.id ORDER BY jumlah DESC, pemasukan DESC
    """, (a, b)).fetchall()

    restock = db.execute("""
        SELECT m.tanggal, p.nama, m.jumlah, m.catatan
        FROM mutasi m JOIN produk p ON p.id = m.produk_id
        WHERE m.jenis = 'masuk' AND m.tanggal BETWEEN ? AND ?
        ORDER BY m.tanggal, m.id
    """, (a, b)).fetchall()

    stok = db.execute(SQL_UNIT + " GROUP BY p.id ORDER BY p.nama").fetchall()

    per = "hari" if (akhir - awal).days <= 31 else "bulan"
    deret = deret_waktu(db, awal, akhir, per)
    db.close()

    dicetak = datetime.now(WIB).strftime("%d-%m-%Y %H:%M") + " WIB"
    pdf = buat_laporan(awal, akhir, dicetak, deret, penjualan, terlaris, restock, stok)

    nama_file = "laporan-moto77_" + a + "_sd_" + b + ".pdf"
    return send_file(pdf, mimetype="application/pdf", as_attachment=True, download_name=nama_file)