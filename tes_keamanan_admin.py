import os
import sys

from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

URL = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
KUNCI_PUBLIK = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "").strip()

if not URL or not KUNCI_PUBLIK.startswith("sb_publishable_"):
    sys.exit("Isi SUPABASE_URL dan SUPABASE_PUBLISHABLE_KEY di file .env dulu untuk menjalankan tes ini.")

# Kunci publik adalah kunci yang "boleh dilihat orang". Dengan kunci ini, TIDAK ADA tabel
# yang boleh bisa dibaca, terutama tabel admin yang berisi hash password.
publik = create_client(URL, KUNCI_PUBLIK)
bahaya = False

for tabel in ("admin", "login_gagal", "produk", "mutasi"):
    try:
        baris = publik.table(tabel).select("*").limit(1).execute().data
    except Exception:
        print("[OK]     tabel " + tabel + ": DITOLAK untuk kunci publik (ini benar)")
        continue
    if baris:
        print("[BAHAYA] tabel " + tabel + ": DAPAT DIBACA lewat kunci publik!")
        bahaya = True
    else:
        print("[OK]     tabel " + tabel + ": tidak ada data yang bisa dibaca kunci publik")

print()
if bahaya:
    print("Segera jalankan ulang bagian 'Keamanan' pada SQL (revoke dan RLS), lalu ulangi tes ini.")
else:
    print("Aman: kunci publik tidak bisa membaca data apa pun.")