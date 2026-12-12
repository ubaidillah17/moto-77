import getpass
import io
import os
import sys

import httpx
from dotenv import load_dotenv
from PIL import Image
from supabase import create_client

load_dotenv()

URL = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
KUNCI_PUBLIK = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "").strip()
KUNCI_RAHASIA = os.environ.get("SUPABASE_SECRET_KEY", "").strip()
BUCKET = "unit-foto"

masalah = []


def lapor(ok, teks):
    print(("[OK]    " if ok else "[GAGAL] ") + teks)
    if not ok:
        masalah.append(teks)


# ---------- 0. Periksa isian .env ----------
if not URL.startswith("https://") or ".supabase.co" not in URL:
    sys.exit("SUPABASE_URL di file .env belum benar. Contoh: https://abcdefgh.supabase.co")
if not KUNCI_PUBLIK.startswith("sb_publishable_"):
    sys.exit("SUPABASE_PUBLISHABLE_KEY harus diawali sb_publishable_ (salin dari Settings > API Keys).")
if not KUNCI_RAHASIA.startswith("sb_secret_"):
    sys.exit("SUPABASE_SECRET_KEY harus diawali sb_secret_ (salin dari Settings > API Keys).")

db = create_client(URL, KUNCI_RAHASIA)        # klien server (kunci rahasia)
publik = create_client(URL, KUNCI_PUBLIK)     # klien publik (kunci publishable)

# ---------- 1. Database: tulis, baca, hapus dengan kunci rahasia ----------
id_tes = None
try:
    hasil = db.table("produk").insert({"nama": "__tes__", "harga": 1}).execute()
    id_tes = hasil.data[0]["id"]
    lapor(True, "Kunci rahasia bisa MENULIS ke tabel produk")

    stok = db.table("produk_stok").select("id,nama,stok").eq("id", id_tes).execute()
    lapor(len(stok.data) == 1 and stok.data[0]["stok"] == 0,
          "View produk_stok bisa dibaca dan stok awal = 0")

    # ---------- 2. Kunci publik TIDAK boleh membaca data ----------
    try:
        baca = publik.table("produk").select("id").execute()
        lapor(len(baca.data) == 0,
              "Kunci publik tidak bisa membaca tabel produk (RLS aktif, hasil kosong)")
    except Exception:
        lapor(True, "Kunci publik DITOLAK saat membaca tabel produk (ini benar)")
except Exception as e:
    lapor(False, "Tabel produk / view produk_stok bermasalah: " + str(e)[:200])
finally:
    if id_tes is not None:
        try:
            db.table("produk").delete().eq("id", id_tes).execute()
        except Exception as e:
            print("Peringatan: baris tes id", id_tes, "gagal dihapus:", str(e)[:100])

# ---------- 3. Penyimpanan foto ----------
nama_tes = "__tes__.jpg"
try:
    nama_bucket = [getattr(b, "name", None) or b.get("name") for b in db.storage.list_buckets()]
    lapor(BUCKET in nama_bucket, "Bucket '" + BUCKET + "' ada")

    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (21, 128, 61)).save(buf, "JPEG")
    db.storage.from_(BUCKET).upload(
        nama_tes, buf.getvalue(), {"content-type": "image/jpeg", "upsert": "true"})
    lapor(True, "Unggah foto dengan kunci rahasia berhasil")

    alamat = db.storage.from_(BUCKET).get_public_url(nama_tes)
    r = httpx.get(alamat, timeout=15)
    lapor(r.status_code == 200 and r.headers.get("content-type", "").startswith("image/"),
          "Foto bisa dibuka lewat alamat publik (bucket benar-benar Public)")
except Exception as e:
    lapor(False, "Penyimpanan foto bermasalah: " + str(e)[:200])
finally:
    try:
        db.storage.from_(BUCKET).remove([nama_tes])
    except Exception:
        pass

# ---------- 4. Pendaftaran publik harus DITUTUP ----------
try:
    r = publik.auth.sign_up({"email": "tes-daftar-moto77@example.com",
                             "password": "TesDaftar-12345-xyz"})
    lapor(False, "PENDAFTARAN PUBLIK MASIH AKTIF. Matikan 'Allow new users to sign up' di "
                 "Authentication > Sign In / Providers.")
    try:
        if r.user:
            db.auth.admin.delete_user(r.user.id)
            print("        (akun percobaan tadi sudah dihapus otomatis)")
    except Exception:
        print("        Hapus manual akun tes-daftar-moto77@example.com di Authentication > Users.")
except Exception as e:
    pesan = str(e).lower()
    if "signup" in pesan and ("disabled" in pesan or "not allowed" in pesan):
        lapor(True, "Pendaftaran publik ditolak (ini benar, hanya akun buatanmu yang bisa login)")
    else:
        print("[?]     Pendaftaran ditolak, tetapi alasannya bukan 'pendaftaran dinonaktifkan':", str(e)[:150])
        print("        Pastikan sendiri di Authentication > Sign In / Providers bahwa "
              "'Allow new users to sign up' sudah MATI.")

# ---------- 5. Login admin (opsional) ----------
email = input("\nEmail admin untuk tes login (kosongkan untuk melewati): ").strip()
if email:
    sandi = getpass.getpass("Password (tidak tampil saat diketik): ")
    try:
        sesi = create_client(URL, KUNCI_PUBLIK).auth.sign_in_with_password(
            {"email": email, "password": sandi})
        lapor(True, "Login berhasil sebagai " + sesi.user.email)
    except Exception as e:
        lapor(False, "Login gagal: " + str(e)[:200])

print()
if masalah:
    print("Ada", len(masalah), "hal yang perlu diperbaiki. Kirim pesan [GAGAL] di atas ke saya.")
else:
    print("Semua tes lulus. Supabase siap dipakai.")