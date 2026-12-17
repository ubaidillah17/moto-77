import hmac
import io
import os
import secrets
import time
import warnings
from datetime import date, datetime, timedelta, timezone
from functools import wraps

from flask import (Blueprint, abort, current_app, flash, redirect, render_template, request, send_file, session, url_for)
from PIL import Image, ImageOps
from httpx import HTTPError
from postgrest import APIError
from werkzeug.security import check_password_hash, generate_password_hash

from database import (BUCKET, DAFTAR_MEREK, WIB, ambil_semua, get_db, hari_ini, satu_unit, semua_unit)
from laporan import buat_laporan

# Tolak gambar dengan jumlah piksel yang tidak masuk akal (gambar "bom")
Image.MAX_IMAGE_PIXELS = 30_000_000
warnings.simplefilter("error", Image.DecompressionBombWarning)

# Semua alamat di file ini diawali /admin
bp = Blueprint("admin", __name__, url_prefix="/admin")

FORMAT_DIIZINKAN = {"JPEG", "PNG", "WEBP"}

DAFTAR_MEREK = [
    "Uwinfly",
    "Pacific",
    "GODA",
    "Agathos",
    "Semoli",
    "Exotic",
]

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
    """Memeriksa, mengecilkan, lalu mengunggah foto ke Supabase Storage.
    Mengembalikan (nama_file, None) bila berhasil, atau (None, pesan_galat) bila gagal."""
    galat_foto = "Foto tidak valid. Gunakan file JPG, PNG, atau WEBP yang tidak rusak."
    try:
        img = Image.open(berkas.stream)
        if img.format not in FORMAT_DIIZINKAN:
            return None, galat_foto
        img.load()  # membaca seluruh gambar; error kalau file rusak
    except Exception:
        return None, galat_foto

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

    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85, optimize=True)

    # Nama file dibuat acak, nama asli dari pengunggah tidak dipakai sama sekali
    nama = "unit-" + secrets.token_hex(8) + ".jpg"
    try:
        get_db().storage.from_(BUCKET).upload(
            nama, buf.getvalue(),
            {"content-type": "image/jpeg", "cache-control": "31536000"})
    except Exception:
        current_app.logger.exception("Gagal mengunggah foto ke Supabase Storage")
        return None, "Foto gagal diunggah ke penyimpanan. Coba lagi sebentar lagi."
    return nama, None


def hapus_foto(nama):
    """Menghapus foto unit dari Supabase Storage (hanya file berawalan 'unit-')."""
    if not nama:
        return
    nama = os.path.basename(nama)
    if nama.startswith("unit-"):
        try:
            get_db().storage.from_(BUCKET).remove([nama])
        except Exception:
            current_app.logger.exception("Gagal menghapus foto %s", nama)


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

    merek = form.get("merek", "").strip()
    if merek not in DAFTAR_MEREK:
        galat.append("Silakan pilih merek yang tersedia.")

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
        "nama": nama, "merek": merek, "harga": harga, "deskripsi": deskripsi,
        "baterai": baterai, "motor": motor,
        "jarak_tempuh": jarak, "kecepatan_maks": kecepatan,
    }
    return data, galat


def baca_tanggal(teks):
    """Memeriksa tanggal (format 2026-12-11). None kalau tidak valid atau di masa depan."""
    try:
        d = datetime.strptime((teks or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        return None
    if d.year < 2020 or d.isoformat() > hari_ini():
        return None
    return d.isoformat()


# ---------- Halaman: login, logout ----------
# Pengunci login: setelah terlalu banyak percobaan gagal, login dikunci sementara
BATAS_GAGAL_AKUN = 5      # gagal login pada satu username
BATAS_GAGAL_IP = 30       # gagal login dari satu alamat IP
JENDELA_MENIT = 15        # dihitung dalam rentang waktu ini

# Hash palsu: dipakai agar waktu respons sama, baik username-nya ada maupun tidak
HASH_PALSU = generate_password_hash(secrets.token_hex(16))


def alamat_klien():
    """Alamat IP pengunjung (di belakang proxy hosting dibaca dari X-Forwarded-For)."""
    teruskan = request.headers.get("X-Forwarded-For", "")
    return (teruskan.split(",")[0].strip() or request.remote_addr or "")[:45]


def waktu_utc(menit_lalu):
    """Waktu 'menit_lalu' menit yang lalu, dalam format UTC untuk filter database."""
    t = datetime.now(timezone.utc) - timedelta(minutes=menit_lalu)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def terkunci(db, username, ip):
    """True kalau username atau alamat IP ini sudah terlalu sering gagal login."""
    batas = waktu_utc(JENDELA_MENIT)
    gagal_akun = db.table("login_gagal").select("id").eq("username", username) \
        .gte("waktu", batas).limit(BATAS_GAGAL_AKUN).execute().data
    if len(gagal_akun) >= BATAS_GAGAL_AKUN:
        return True
    if ip:
        gagal_ip = db.table("login_gagal").select("id").eq("ip", ip) \
            .gte("waktu", batas).limit(BATAS_GAGAL_IP).execute().data
        if len(gagal_ip) >= BATAS_GAGAL_IP:
            return True
    return False


@bp.route("/login", methods=["GET", "POST"])
def login():
    if "admin_id" in session:
        return redirect(url_for("admin.dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()[:30]
        password = request.form.get("password", "")[:200]
        ip = alamat_klien()

        try:
            db = get_db()

            if terkunci(db, username, ip):
                time.sleep(1)
                flash("Terlalu banyak percobaan login yang gagal. Coba lagi dalam "
                      + str(JENDELA_MENIT) + " menit.", "error")
                return render_template("admin/login.html")

            data = []
            if username:
                data = db.table("admin").select("id,username,password_hash") \
                    .eq("username", username).limit(1).execute().data
            admin = data[0] if data else None

            # Pemeriksaan password selalu dijalankan, supaya waktu respons
            # tidak membocorkan apakah username tersebut ada.
            cocok = check_password_hash(admin["password_hash"] if admin else HASH_PALSU, password)

            if admin and cocok:
                db.table("login_gagal").delete().eq("username", username).execute()
                session.clear()
                session.permanent = True
                session["admin_id"] = admin["id"]
                session["admin_username"] = admin["username"]
                return redirect(url_for("admin.dashboard"))

            db.table("login_gagal").insert({"username": username, "ip": ip}).execute()
            db.table("login_gagal").delete().lt("waktu", waktu_utc(24 * 60)).execute()  # bersihkan catatan lama
        except (APIError, HTTPError):
            current_app.logger.exception("Login: gagal menghubungi Supabase")
            flash("Layanan sedang tidak dapat dihubungi. Coba lagi sebentar lagi.", "error")
            return render_template("admin/login.html")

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


def deret_waktu(awal, akhir, per):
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
    baris = ambil_semua(lambda: get_db().table("mutasi")
                        .select("tanggal,jenis,jumlah,harga_satuan")
                        .gte("tanggal", awal.isoformat())
                        .lte("tanggal", akhir.isoformat())
                        .order("id"))

    masuk = {k: 0 for k in kunci}
    keluar = {k: 0 for k in kunci}
    uang = {k: 0 for k in kunci}
    for b in baris:
        k = b["tanggal"][:panjang]
        if k not in masuk:
            continue
        if b["jenis"] == "masuk":
            masuk[k] += b["jumlah"]
        else:
            keluar[k] += b["jumlah"]
            uang[k] += b["jumlah"] * (b["harga_satuan"] or 0)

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

    unit = semua_unit()
    awal, akhir, per = batas_rentang(rentang)
    grafik = deret_waktu(awal, akhir, per)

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
    unit = sorted(semua_unit(), key=lambda u: -u["id"])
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
            nama_foto, alasan = simpan_foto(berkas)
            if alasan:
                nama_foto = ""
                galat.append(alasan)

        if galat:
            for g in galat:
                flash(g, "error")
            return render_template("admin/unit_form.html", p=None,
                                   isian=request.form, judul="Tambah Unit")

        db = get_db()
        id_baru = None
        try:
            baru = db.table("produk").insert({**data, "gambar": nama_foto}).execute().data[0]
            id_baru = baru["id"]
            if stok_awal > 0:
                db.table("mutasi").insert({
                    "produk_id": id_baru, "jenis": "masuk", "jumlah": stok_awal,
                    "tanggal": hari_ini(), "catatan": "Stok awal",
                }).execute()
        except Exception:
            current_app.logger.exception("Gagal menyimpan unit baru")
            if id_baru is not None:
                try:
                    db.table("produk").delete().eq("id", id_baru).execute()
                except Exception:
                    current_app.logger.exception("Gagal membatalkan unit %s", id_baru)
            hapus_foto(nama_foto)
            flash("Unit gagal disimpan ke database. Coba lagi sebentar lagi.", "error")
            return render_template("admin/unit_form.html", p=None,
                                   isian=request.form, judul="Tambah Unit")

        flash("Unit '" + data["nama"] + "' berhasil ditambahkan.", "sukses")
        return redirect(url_for("admin.daftar_unit"))

    return render_template("admin/unit_form.html", p=None, isian={},
                           judul="Tambah Unit")


@bp.route("/unit/<int:unit_id>/edit", methods=["GET", "POST"])
@login_required
def edit_unit(unit_id):
    p = satu_unit(unit_id)
    if p is None:
        abort(404)

    if request.method == "POST":
        data, galat = baca_form(request.form)

        foto_baru = None
        berkas = request.files.get("foto")
        if berkas and berkas.filename and not galat:
            foto_baru, alasan = simpan_foto(berkas)
            if alasan:
                galat.append(alasan)

        if galat:
            for g in galat:
                flash(g, "error")
            return render_template("admin/unit_form.html", p=p,
                                   isian=request.form, judul="Edit Unit")

        try:
            get_db().table("produk").update(
                {**data, "gambar": foto_baru or p["gambar"]}
            ).eq("id", unit_id).execute()
        except Exception:
            current_app.logger.exception("Gagal memperbarui unit %s", unit_id)
            hapus_foto(foto_baru)
            flash("Perubahan gagal disimpan ke database. Coba lagi sebentar lagi.", "error")
            return render_template("admin/unit_form.html", p=p,
                                   isian=request.form, judul="Edit Unit")

        if foto_baru:
            hapus_foto(p["gambar"])  # buang foto lama yang sudah diganti

        flash("Unit '" + data["nama"] + "' berhasil diperbarui.", "sukses")
        return redirect(url_for("admin.daftar_unit"))

    return render_template("admin/unit_form.html", p=p, isian=p, judul="Edit Unit")


@bp.route("/unit/<int:unit_id>/hapus", methods=["POST"])
@login_required
def hapus_unit(unit_id):
    p = satu_unit(unit_id)
    if p is None:
        abort(404)

    db = get_db()
    terjual = db.table("mutasi").select("id").eq("produk_id", unit_id) \
        .eq("jenis", "keluar").limit(1).execute().data

    if terjual:
        flash("Unit ini sudah punya riwayat penjualan, jadi tidak bisa dihapus "
              "supaya laporan tetap akurat.", "error")
        return redirect(url_for("admin.daftar_unit"))

    db.table("mutasi").delete().eq("produk_id", unit_id).execute()
    db.table("produk").delete().eq("id", unit_id).execute()

    hapus_foto(p["gambar"])
    flash("Unit '" + p["nama"] + "' sudah dihapus.", "sukses")
    return redirect(url_for("admin.daftar_unit"))


# ---------- Stok: penjualan dan restock ----------
@bp.route("/unit/<int:unit_id>/stok")
@login_required
def stok_unit(unit_id):
    p = satu_unit(unit_id)
    if p is None:
        abort(404)
    riwayat = get_db().table("mutasi").select("*").eq("produk_id", unit_id) \
        .order("tanggal", desc=True).order("id", desc=True).limit(30).execute().data
    return render_template("admin/unit_stok.html", p=p, riwayat=riwayat,
                           tanggal_default=hari_ini())


@bp.route("/unit/<int:unit_id>/jual", methods=["POST"])
@login_required
def catat_penjualan(unit_id):
    p = satu_unit(unit_id)
    if p is None:
        abort(404)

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
        for g in galat:
            flash(g, "error")
        return redirect(url_for("admin.stok_unit", unit_id=unit_id))

    get_db().table("mutasi").insert({
        "produk_id": unit_id, "jenis": "keluar", "jumlah": jumlah,
        "harga_satuan": harga, "tanggal": tanggal, "catatan": catatan,
    }).execute()

    sisa = p["stok"] - jumlah
    pesan = "Penjualan tercatat. Sisa stok: " + str(sisa) + " unit."
    if sisa == 0:
        pesan += " Unit ini sekarang berstatus SOLD di katalog."
    flash(pesan, "sukses")
    return redirect(url_for("admin.stok_unit", unit_id=unit_id))


@bp.route("/unit/<int:unit_id>/restock", methods=["POST"])
@login_required
def catat_restock(unit_id):
    p = satu_unit(unit_id)
    if p is None:
        abort(404)

    jumlah = angka(request.form.get("jumlah"), 1, 10000)
    tanggal = baca_tanggal(request.form.get("tanggal"))
    catatan = request.form.get("catatan", "").strip()[:200]

    galat = []
    if jumlah is None:
        galat.append("Jumlah restock harus angka bulat, minimal 1.")
    if tanggal is None:
        galat.append("Tanggal tidak valid (tidak boleh di masa depan).")

    if galat:
        for g in galat:
            flash(g, "error")
        return redirect(url_for("admin.stok_unit", unit_id=unit_id))

    get_db().table("mutasi").insert({
        "produk_id": unit_id, "jenis": "masuk", "jumlah": jumlah,
        "tanggal": tanggal, "catatan": catatan,
    }).execute()

    flash("Restock tercatat. Stok sekarang: " + str(p["stok"] + jumlah) + " unit.", "sukses")
    return redirect(url_for("admin.stok_unit", unit_id=unit_id))


@bp.route("/mutasi/<int:mutasi_id>/hapus", methods=["POST"])
@login_required
def hapus_mutasi(mutasi_id):
    """Membatalkan satu catatan (misalnya salah input)."""
    db = get_db()
    data = db.table("mutasi").select("*").eq("id", mutasi_id).limit(1).execute().data
    if not data:
        abort(404)
    m = data[0]

    p = satu_unit(m["produk_id"])
    if p is None:
        abort(404)

    if m["jenis"] == "masuk" and p["stok"] - m["jumlah"] < 0:
        flash("Catatan restock ini tidak bisa dihapus karena stok akan menjadi minus "
              "(unit dari catatan ini sudah terjual).", "error")
        return redirect(url_for("admin.stok_unit", unit_id=m["produk_id"]))

    db.table("mutasi").delete().eq("id", mutasi_id).execute()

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

    mentah = ambil_semua(lambda: db.table("mutasi")
                         .select("id,tanggal,jenis,jumlah,harga_satuan,catatan,produk(id,nama)")
                         .gte("tanggal", a).lte("tanggal", b)
                         .order("tanggal").order("id"))

    penjualan = []
    restock = []
    ringkas = {}   # id unit -> {nama, jumlah, pemasukan}
    for m in mentah:
        nama = (m.get("produk") or {}).get("nama", "(unit dihapus)")
        if m["jenis"] == "keluar":
            harga = m["harga_satuan"] or 0
            penjualan.append({"tanggal": m["tanggal"], "nama": nama, "jumlah": m["jumlah"],
                              "harga": harga, "total": m["jumlah"] * harga,
                              "catatan": m["catatan"]})
            kunci = (m.get("produk") or {}).get("id", nama)
            r = ringkas.setdefault(kunci, {"nama": nama, "jumlah": 0, "pemasukan": 0})
            r["jumlah"] += m["jumlah"]
            r["pemasukan"] += m["jumlah"] * harga
        else:
            restock.append({"tanggal": m["tanggal"], "nama": nama, "jumlah": m["jumlah"],
                            "catatan": m["catatan"]})

    if len(penjualan) > 2000:
        flash("Transaksi pada rentang ini terlalu banyak. Pilih rentang yang lebih pendek.", "error")
        return redirect(url_for("admin.laporan"))

    terlaris = sorted(ringkas.values(), key=lambda r: (-r["jumlah"], -r["pemasukan"]))
    stok = sorted(semua_unit(), key=lambda u: u["nama"].lower())

    per = "hari" if (akhir - awal).days <= 31 else "bulan"
    deret = deret_waktu(awal, akhir, per)

    dicetak = datetime.now(WIB).strftime("%d-%m-%Y %H:%M") + " WIB"
    pdf = buat_laporan(awal, akhir, dicetak, deret, penjualan, terlaris, restock, stok)

    nama_file = "laporan-moto77_" + a + "_sd_" + b + ".pdf"
    return send_file(pdf, mimetype="application/pdf", as_attachment=True,
                     download_name=nama_file)