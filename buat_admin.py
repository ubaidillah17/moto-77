import getpass

from werkzeug.security import generate_password_hash

from database import get_db, init_db

init_db()

username = input("Username admin: ").strip()
if not username:
    print("Username tidak boleh kosong.")
    raise SystemExit

password = getpass.getpass("Password (minimal 8 karakter): ")
ulang = getpass.getpass("Ulangi password: ")

if len(password) < 8:
    print("Password terlalu pendek, minimal 8 karakter.")
    raise SystemExit

if password != ulang:
    print("Kedua password tidak sama.")
    raise SystemExit

hash_password = generate_password_hash(password)

db = get_db()
ada = db.execute("SELECT id FROM admin WHERE username = ?", (username,)).fetchone()

if ada:
    db.execute("UPDATE admin SET password_hash = ? WHERE username = ?",
               (hash_password, username))
    print("Password untuk admin '" + username + "' sudah diperbarui.")
else:
    db.execute("INSERT INTO admin (username, password_hash) VALUES (?, ?)",
               (username, hash_password))
    print("Admin '" + username + "' berhasil dibuat.")

db.commit()
db.close()