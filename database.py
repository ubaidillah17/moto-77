import os
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

# Waktu Indonesia Barat (WIB = UTC+7)
WIB = timezone(timedelta(hours=7))

SUPABASE_URL = (os.getenv("SUPABASE_URL") or "").strip().rstrip("/")
SUPABASE_SECRET_KEY = (os.getenv("SUPABASE_SECRET_KEY") or "").strip()

BUCKET = "unit-foto"

# Daftar merek yang tampil di katalog dan di form admin.
# Untuk menambah merek baru, tambahkan namanya di sini lalu simpan ke GitHub.
DAFTAR_MEREK = ["Uwinfly", "Pacific", "GODA", "Agathos", "Semoli", "Exotic"]

if not SUPABASE_URL or not SUPABASE_SECRET_KEY:
    raise RuntimeError(
        "Konfigurasi Supabase belum lengkap. Pastikan "
        "SUPABASE_URL dan SUPABASE_SECRET_KEY sudah diatur."
    )

_db = None


def hari_ini():
    """Tanggal hari ini (WIB) dalam format 2026-12-11."""
    return datetime.now(WIB).date().isoformat()


def get_db():
    """Klien Supabase untuk server (memakai kunci rahasia). Dibuat sekali, dipakai ulang."""
    global _db
    if _db is None:
        _db = create_client(SUPABASE_URL, SUPABASE_SECRET_KEY)
    return _db


def foto_url(nama):
    """Mengubah nama file foto menjadi alamat publiknya di Supabase Storage."""
    if not nama:
        return ""
    return SUPABASE_URL + "/storage/v1/object/public/" + BUCKET + "/" + nama


def ambil_semua(bangun_query, ukuran=1000):
    """Mengambil SEMUA baris, halaman demi halaman (Supabase membatasi 1000 baris per permintaan).
    bangun_query: fungsi tanpa argumen yang mengembalikan query baru yang sudah diurutkan."""
    hasil = []
    awal = 0
    while True:
        data = bangun_query().range(awal, awal + ukuran - 1).execute().data
        hasil.extend(data)
        if len(data) < ukuran:
            return hasil
        awal += ukuran


def semua_unit():
    """Semua unit beserta stoknya (dari view produk_stok), urut berdasarkan id."""
    return ambil_semua(lambda: get_db().table("produk_stok").select("*").order("id"))


def satu_unit(unit_id):
    """Satu unit beserta stoknya, atau None kalau tidak ada."""
    data = get_db().table("produk_stok").select("*").eq("id", unit_id).limit(1).execute().data
    return data[0] if data else None