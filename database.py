import os
import sqlite3
from datetime import datetime, timedelta, timezone

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "moto77.db")

# Waktu Indonesia Barat (WIB = UTC+7)
WIB = timezone(timedelta(hours=7))


def hari_ini():
    """Tanggal hari ini (WIB) dalam format 2026-12-11."""
    return datetime.now(WIB).date().isoformat()


def get_db():
    """Membuka koneksi ke database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # supaya kolom bisa dipanggil dengan nama
    return conn


def init_db():
    """Membuat tabel kalau belum ada."""
    db = get_db()

    db.execute("""
        CREATE TABLE IF NOT EXISTS produk (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nama TEXT NOT NULL,
            harga INTEGER NOT NULL,
            deskripsi TEXT,
            baterai TEXT,
            motor TEXT,
            jarak_tempuh INTEGER,
            kecepatan_maks INTEGER,
            gambar TEXT
        )
    """)

    db.execute("""
        CREATE TABLE IF NOT EXISTS admin (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL
        )
    """)

    # Catatan pergerakan stok (unit masuk / unit keluar)
    db.execute("""
        CREATE TABLE IF NOT EXISTS mutasi (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            produk_id INTEGER NOT NULL,
            jenis TEXT NOT NULL CHECK (jenis IN ('masuk', 'keluar')),
            jumlah INTEGER NOT NULL CHECK (jumlah > 0),
            harga_satuan INTEGER,
            tanggal TEXT NOT NULL,
            catatan TEXT,
            dibuat_pada TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (produk_id) REFERENCES produk(id)
        )
    """)

    db.commit()
    db.close()