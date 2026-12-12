from datetime import date, datetime, timedelta, timezone

from app.models.jadwal import Jadwal


def _first_session_date(semester_start: date, target_hari: int) -> date:
    """Menghitung tanggal sesi pertama (hari 1=Senin .. 6=Sabtu) >= semester_start."""
    target_weekday = target_hari - 1  # Python weekday: Monday=0 .. Saturday=5
    delta = (target_weekday - semester_start.weekday()) % 7
    return semester_start + timedelta(days=delta)


def export_schedules_to_ics(
    jadwals: list[Jadwal],
    semester_start: date = date(2026, 2, 2),
    semester_end: date = date(2026, 6, 15),
) -> str:
    """
    Mengekspor daftar jadwal ke format iCalendar (.ics) sesuai RFC 5545:
    - Line ending wajib CRLF (\\r\\n)
    - UID stabil per jadwal (jadwal-{id}@sevima-mini.local)
    - SEQUENCE mengikuti jadwal.sequence agar re-import memperbarui event
    - DTSTART/DTEND & RRULE UNTIL dalam UTC (akhiran Z)
    """
    dtstamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    until_utc = datetime(
        semester_end.year, semester_end.month, semester_end.day, 23, 59, 59, tzinfo=timezone.utc
    ).strftime("%Y%m%dT%H%M%SZ")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SEVIMA-Mini//Academic Schedule//ID",
        "CALSCALE:GREGORIAN",
    ]

    for j in jadwals:
        first_day = _first_session_date(semester_start, j.hari)
        dtstart = datetime(
            first_day.year, first_day.month, first_day.day,
            j.jam_mulai.hour, j.jam_mulai.minute, j.jam_mulai.second,
            tzinfo=timezone.utc,
        ).strftime("%Y%m%dT%H%M%SZ")
        dtend = datetime(
            first_day.year, first_day.month, first_day.day,
            j.jam_selesai.hour, j.jam_selesai.minute, j.jam_selesai.second,
            tzinfo=timezone.utc,
        ).strftime("%Y%m%dT%H%M%SZ")
        summary = f"Kelas #{j.kelas_id} ({j.ruangan_kode})"
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:jadwal-{j.id}@sevima-mini.local",
                f"DTSTAMP:{dtstamp}",
                f"SEQUENCE:{j.sequence}",
                f"DTSTART:{dtstart}",
                f"DTEND:{dtend}",
                f"RRULE:FREQ=WEEKLY;UNTIL={until_utc}",
                f"SUMMARY:{summary}",
                f"LOCATION:{j.ruangan_kode}",
                "END:VEVENT",
            ]
        )

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
