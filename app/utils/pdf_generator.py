from io import BytesIO
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"


def render_transcript_html(transcript: dict) -> str:
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("transcript.html")
    return template.render(**transcript)


def generate_transcript_pdf(transcript: dict) -> bytes:
    """
    Menghasilkan file PDF resmi TRANSKRIP AKADEMIK menggunakan ReportLab:
    - Header: Logo/Emblem Universitas + judul 'TRANSKRIP AKADEMIK'
    - Biodata: NIM, Nama, Program Studi, Fakultas, Angkatan
    - Per semester: tabel [Kode MK | Nama MK | SKS | Nilai | Mutu] + IPS
    - Footer: Total SKS Lulus, IPK, Predikat Kelulusan, dan TTD Dekan
    """
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"Transkrip Akademik - {transcript['biodata']['nim']}",
    )

    styles = getSampleStyleSheet()
    navy = colors.HexColor("#0f4c81")
    title_style = ParagraphStyle(
        "TranscriptTitle",
        parent=styles["Heading1"],
        fontSize=15,
        textColor=navy,
        alignment=1,
        spaceAfter=4,
    )
    sub_style = ParagraphStyle(
        "TranscriptSub",
        parent=styles["Normal"],
        fontSize=9.5,
        textColor=colors.HexColor("#475569"),
        alignment=1,
        spaceAfter=10,
    )
    sem_style = ParagraphStyle(
        "SemHeader",
        parent=styles["Heading3"],
        fontSize=10.5,
        textColor=navy,
        spaceBefore=8,
        spaceAfter=4,
    )

    biodata = transcript["biodata"]
    summary = transcript["summary"]

    elements: list = [
        Paragraph("UNIVERSITAS SEVIMA MINI", title_style),
        Paragraph(
            f"{biodata['fakultas']} &mdash; Program Studi {biodata['program_studi']}",
            sub_style,
        ),
        Paragraph("<b>TRANSKRIP AKADEMIK</b>", title_style),
        Spacer(1, 4 * mm),
    ]

    bio_table = Table(
        [
            ["NIM", f": {biodata['nim']}", "Program Studi", f": {biodata['program_studi']}"],
            ["Nama", f": {biodata['nama_lengkap']}", "Angkatan", f": {biodata['angkatan']}"],
        ],
        colWidths=[24 * mm, 62 * mm, 30 * mm, 62 * mm],
    )
    bio_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(bio_table)
    elements.append(Spacer(1, 4 * mm))

    for sem in transcript["semesters"]:
        elements.append(
            Paragraph(f"Semester {sem['semester']} (IPS: {sem['ips']})", sem_style)
        )
        rows = [["Kode MK", "Nama Mata Kuliah", "SKS", "Nilai", "Mutu"]]
        for mk in sem["courses"]:
            rows.append([mk["kode_mk"], mk["nama_mk"], str(mk["sks"]), mk["nilai"], mk["mutu"]])

        grade_table = Table(rows, colWidths=[24 * mm, 94 * mm, 16 * mm, 18 * mm, 26 * mm])
        grade_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), navy),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("ALIGN", (2, 0), (-1, -1), "CENTER"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#94a3b8")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ]
            )
        )
        elements.append(grade_table)

    elements.append(Spacer(1, 6 * mm))
    summary_table = Table(
        [
            ["Total SKS Lulus", f": {summary['total_sks_lulus']} SKS"],
            ["Indeks Prestasi Kumulatif (IPK)", f": {summary['ipk']}"],
            ["Predikat Kelulusan", f": {summary['predikat']}"],
        ],
        colWidths=[58 * mm, 120 * mm],
    )
    summary_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                ("LINEABOVE", (0, 0), (-1, 0), 1.2, navy),
                ("TOPPADDING", (0, 0), (-1, 0), 6),
            ]
        )
    )
    elements.append(summary_table)
    elements.append(Spacer(1, 10 * mm))

    sig_table = Table(
        [
            ["", "Mengetahui,"],
            ["", f"Dekan {biodata['fakultas']}"],
            ["", ""],
            ["", "Prof. Dr. Dekan Akademik, M.Kom."],
        ],
        colWidths=[110 * mm, 68 * mm],
    )
    sig_table.setStyle(
        TableStyle(
            [
                ("ALIGN", (1, 0), (1, -1), "CENTER"),
                ("FONTSIZE", (1, 0), (1, -1), 9),
                ("FONTNAME", (1, 3), (1, 3), "Helvetica-Bold"),
                ("LINEABOVE", (1, 3), (1, 3), 0.8, colors.black),
                ("TOPPADDING", (1, 2), (1, 2), 20),
            ]
        )
    )
    elements.append(sig_table)

    doc.build(elements)
    return buffer.getvalue()
