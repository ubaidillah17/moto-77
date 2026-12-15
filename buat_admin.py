import getpass
import re

from werkzeug.security import generate_password_hash

from database import get_db

username = input("Username admin (3-30 karakter: huruf kecil, angka, titik, strip, garis bawah): ").strip().lower()
if not re.fullmatch(r"[a-z0-9._-]{3,30}", username):
    raise SystemExit("Username tidak valid. Pakai 3-30 karakter: huruf kecil, angka, titik, strip, atau garis bawah.")

password = getpass.getpass("Password (minimal 10 karakter): ")
ulang = getpass.getpass("Ulangi password: ")

if len(password) < 10:
    raise SystemExit("Password terlalu pendek, minimal 10 karakter.")
if password != ulang:
    raise SystemExit("Kedua password tidak sama.")

hash_password = generate_password_hash(password)

db = get_db()
ada = db.table("admin").select("id").eq("username", username).limit(1).execute().data

if ada:
    db.table("admin").update({"password_hash": hash_password}).eq("username", username).execute()
    print("Password untuk admin '" + username + "' sudah diperbarui.")
else:
    db.table("admin").insert({"username": username, "password_hash": hash_password}).execute()
    print("Admin '" + username + "' berhasil dibuat.")

# Buka kunci kalau akun ini sedang terkunci karena terlalu sering gagal login
db.table("login_gagal").delete().eq("username", username).execute()