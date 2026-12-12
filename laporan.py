from io import BytesIO
from math import ceil
from xml.sax.saxutils import escape

from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.charts.legends import Legend
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

HIJAU = colors.HexColor("#15803d")
ORANYE = colors.HexColor("#f97316")
ABU = colors.HexColor("#6b7280")
ABU_MUDA = colors.HexColor("#f3f4f6")
GARIS = colors.HexColor("#e5e7eb")

_gaya = getSampleStyleSheet()
JUDUL = ParagraphStyle("judul", parent=_gaya["Title"], fontSize=20, leading=24,
                       textColor=HIJAU, alignment=0, spaceAfter=2)
SUB = ParagraphStyle("sub", parent=_gaya["Normal"], textColor=ABU, fontSize=10, leading=13)
H2 = ParagraphStyle("h2", parent=_gaya["Heading2"], fontSize=13, spaceBefore=16, spaceAfter=6,
                    keepWithNext=1)
SEL = ParagraphStyle("sel", parent=_gaya["Normal"], fontSize=8.5, leading=10.5)
KOSONG = ParagraphStyle("kosong", parent=_gaya["Normal"], fontSize=9, textColor=ABU)
KOTAK_ANGKA = ParagraphStyle("kotak_angka", parent=_gaya["Normal"], fontSize=13, leading=16,
                             textColor=HIJAU, alignment=1, fontName="Helvetica-Bold")
KOTAK_LABEL = ParagraphStyle("kotak_label", parent=_gaya["Normal"], fontSize=8.5, leading=10,
                             textColor=ABU, alignment=1)


def rp(nilai):
    """8500000 -> 'Rp 8.500.000'"""
    return "Rp " + f"{int(nilai):,}".replace(",", ".")


def tgl(iso):
    """2026-12-11 -> 11-12-2026"""
    tahun, bulan, hari = iso.split("-")
    return f"{hari}-{bulan}-{tahun}"


def aman(teks):
    """Membersihkan teks untuk PDF: karakter yang tidak didukung font diganti '?'."""
    teks = str(teks or "")
    teks = teks.encode("cp1252", "replace").decode("cp1252")
    return escape(teks)


def _tabel(kepala, baris, lebar, kolom_kanan=(), total=None):
    data = [kepala] + baris
    if total:
        data.append(total)

    perintah = [
        ("BACKGROUND", (0, 0), (-1, 0), HIJAU),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, ABU_MUDA]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, GARIS),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for k in kolom_kanan:
        perintah.append(("ALIGN", (k, 0), (k, -1), "RIGHT"))
    if total:
        perintah += [
            ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#dcfce7")),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ("LINEABOVE", (0, -1), (-1, -1), 0.8, HIJAU),
        ]

    t = Table(data, colWidths=[w * cm for w in lebar], repeatRows=1)
    t.setStyle(TableStyle(perintah))
    return t


def _grafik(deret):
    """Grafik batang: unit masuk vs unit terjual."""
    masuk, keluar, label = deret["masuk"], deret["keluar"], deret["label"]
    maks = max(max(masuk), max(keluar), 1)
    langkah = max(1, ceil(maks / 5))
    puncak = langkah * (ceil(maks / langkah) + (1 if maks % langkah == 0 else 0))

    d = Drawing(480, 200)
    bc = VerticalBarChart()
    bc.x, bc.y, bc.width, bc.height = 40, 45, 425, 120
    bc.data = [masuk, keluar]
    bc.bars[0].fillColor = HIJAU
    bc.bars[1].fillColor = ORANYE
    bc.bars.strokeColor = None
    bc.groupSpacing = 4
    bc.valueAxis.valueMin = 0
    bc.valueAxis.valueMax = puncak
    bc.valueAxis.valueStep = langkah
    bc.valueAxis.labels.fontSize = 7
    bc.valueAxis.labels.fontName = "Helvetica"
    bc.valueAxis.gridStrokeColor = GARIS
    bc.valueAxis.visibleGrid = True
    bc.categoryAxis.categoryNames = label
    bc.categoryAxis.labels.fontSize = 6.5
    bc.categoryAxis.labels.fontName = "Helvetica"
    if len(label) > 12:
        bc.categoryAxis.labels.angle = 90
        bc.categoryAxis.labels.boxAnchor = "e"
        bc.categoryAxis.labels.dy = -2
    d.add(bc)

    legenda = Legend()
    legenda.x, legenda.y = 150, 188
    legenda.alignment = "right"
    legenda.fontSize = 8
    legenda.fontName = "Helvetica"
    legenda.columnMaximum = 1
    legenda.deltax = 110
    legenda.dxTextSpace = 5
    legenda.colorNamePairs = [(HIJAU, "Unit masuk (restock)"),
                              (ORANYE, "Unit keluar (terjual)")]
    d.add(legenda)
    return d


def _kaki(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(ABU)
    canvas.drawString(2 * cm, 1.1 * cm, "Moto 77 - Laporan Penjualan")
    canvas.drawRightString(A4[0] - 2 * cm, 1.1 * cm, "Halaman " + str(doc.page))
    canvas.restoreState()


def buat_laporan(awal, akhir, dicetak, deret, penjualan, terlaris, restock, stok):
    """Membuat laporan PDF dan mengembalikannya sebagai BytesIO.

    awal, akhir : objek date
    dicetak     : teks waktu cetak, misalnya '11-12-2026 14:30 WIB'
    deret       : hasil deret_waktu() (total dan data grafik)
    penjualan   : baris-baris (tanggal, nama, jumlah, harga, total, catatan)
    terlaris    : baris-baris (nama, jumlah, pemasukan)
    restock     : baris-baris (tanggal, nama, jumlah, catatan)
    stok        : baris-baris unit (nama, harga, stok)
    """
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm, bottomMargin=2 * cm,
        title="Laporan Penjualan Moto 77", author="Moto 77",
    )
    cerita = []

    # ----- Judul -----
    cerita.append(Paragraph("Laporan Penjualan Moto 77", JUDUL))
    cerita.append(Paragraph("Periode: <b>" + tgl(awal.isoformat()) + "</b> sampai <b>"
                            + tgl(akhir.isoformat()) + "</b>", SUB))
    cerita.append(Paragraph("Dicetak: " + aman(dicetak), SUB))
    cerita.append(Spacer(1, 12))

    # ----- Ringkasan -----
    kotak = Table(
        [
            [Paragraph(str(deret["total_keluar"]), KOTAK_ANGKA),
             Paragraph(rp(deret["total_pemasukan"]), KOTAK_ANGKA),
             Paragraph(str(len(penjualan)), KOTAK_ANGKA),
             Paragraph(str(deret["total_masuk"]), KOTAK_ANGKA)],
            [Paragraph("Unit terjual", KOTAK_LABEL),
             Paragraph("Total pemasukan", KOTAK_LABEL),
             Paragraph("Jumlah transaksi", KOTAK_LABEL),
             Paragraph("Unit masuk (restock)", KOTAK_LABEL)],
        ],
        colWidths=[4.25 * cm] * 4,
    )
    kotak.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, GARIS),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, GARIS),
        ("BACKGROUND", (0, 0), (-1, -1), ABU_MUDA),
        ("TOPPADDING", (0, 0), (-1, 0), 10),
        ("BOTTOMPADDING", (0, 1), (-1, 1), 10),
    ]))
    cerita.append(kotak)

    # ----- Grafik -----
    cerita.append(Paragraph("Grafik Pergerakan Unit", H2))
    cerita.append(_grafik(deret))

    # ----- Rincian penjualan -----
    cerita.append(Paragraph("Rincian Penjualan", H2))
    if penjualan:
        baris = []
        for i, p in enumerate(penjualan, start=1):
            baris.append([
                str(i), tgl(p["tanggal"]), Paragraph(aman(p["nama"]), SEL),
                str(p["jumlah"]), rp(p["harga"]), rp(p["total"]),
                Paragraph(aman(p["catatan"]), SEL),
            ])
        total = ["", "", "TOTAL", str(deret["total_keluar"]), "",
                 rp(deret["total_pemasukan"]), ""]
        cerita.append(_tabel(
            ["No", "Tanggal", "Unit", "Jml", "Harga/unit", "Total", "Catatan"],
            baris, [0.9, 2.2, 4.3, 1.1, 2.9, 2.9, 2.7],
            kolom_kanan=(3, 4, 5), total=total))
    else:
        cerita.append(Paragraph("Tidak ada penjualan pada periode ini.", KOSONG))

    # ----- Unit terlaris -----
    cerita.append(Paragraph("Unit Terlaris", H2))
    if terlaris:
        baris = [[str(i), Paragraph(aman(t["nama"]), SEL), str(t["jumlah"]), rp(t["pemasukan"])]
                 for i, t in enumerate(terlaris, start=1)]
        cerita.append(_tabel(["No", "Unit", "Terjual", "Pemasukan"], baris,
                             [1, 8, 3, 5], kolom_kanan=(2, 3)))
    else:
        cerita.append(Paragraph("Belum ada unit terjual pada periode ini.", KOSONG))

    # ----- Restock -----
    cerita.append(Paragraph("Unit Masuk (Restock)", H2))
    if restock:
        baris = [[str(i), tgl(r["tanggal"]), Paragraph(aman(r["nama"]), SEL), str(r["jumlah"]),
                  Paragraph(aman(r["catatan"]), SEL)]
                 for i, r in enumerate(restock, start=1)]
        total = ["", "", "TOTAL", str(deret["total_masuk"]), ""]
        cerita.append(_tabel(["No", "Tanggal", "Unit", "Jumlah", "Catatan"], baris,
                             [1, 2.5, 7, 2, 4.5], kolom_kanan=(3,), total=total))
    else:
        cerita.append(Paragraph("Tidak ada unit masuk pada periode ini.", KOSONG))

    # ----- Stok saat ini -----
    cerita.append(Paragraph("Stok Saat Ini (per tanggal cetak)", H2))
    if stok:
        baris = [[str(i), Paragraph(aman(s["nama"]), SEL), rp(s["harga"]),
                  str(s["stok"]) if s["stok"] > 0 else "0 (SOLD)"]
                 for i, s in enumerate(stok, start=1)]
        total = ["", "TOTAL UNIT TERSEDIA", "", str(sum(max(s["stok"], 0) for s in stok))]
        cerita.append(_tabel(["No", "Unit", "Harga katalog", "Stok"], baris,
                             [1, 9, 4, 3], kolom_kanan=(2, 3), total=total))
    else:
        cerita.append(Paragraph("Belum ada unit di katalog.", KOSONG))

    doc.build(cerita, onFirstPage=_kaki, onLaterPages=_kaki)
    buf.seek(0)
    return buf