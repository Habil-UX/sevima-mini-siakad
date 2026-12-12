# Architecture Decision Record (ADR-005): Algoritma Deteksi Bentrok 3D (Sweep-Line vs Interval Tree) & Concurrency Control (Minggu 7)

**Status**: Accepted | **Tanggal**: Minggu 7 | **Lingkup**: Modul Jadwal & Ruangan (`Ruangan`, `Dosen`, `Kelas`, `Jadwal`, `conflict_detector`, `SchedulingService`)

---

## 1. Konteks
Modul **Jadwal & Ruangan** memisahkan jadwal dari `matakuliah` menjadi 4 entitas (`Ruangan`, `Dosen`, `Kelas`, `Jadwal`) untuk mendukung kelas paralel dan pertemuan multi-sesi per minggu. Dokumen tugas menyarankan optimasi menggunakan **Interval Tree**, namun perlu dievaluasi secara objektif terhadap skala nyata jadwal kampus (~600 jadwal/semester) serta risiko *concurrency* saat dua admin menyimpan jadwal bersamaan.

## 2. Keputusan Arsitektur

### A. Grouping + Sort & Sweep $O(n \log n + k)$ vs Interval Tree (Ditunda)
- **Keputusan**: Menggunakan **Grouping + Sort & Sweep** di `detect_schedule_conflict()` dengan tetap menyimpan implementasi **Naive $O(n^2)$** (`detect_conflicts_naive()` via `itertools.combinations`) sebagai *ground-truth* untuk *differential testing*. Penggunaan library eksternal `intervaltree` **ditunda**.
- **Bukti Benchmark Nyata ($N = 600$ jadwal, 25 ruangan, 50 dosen, 6 hari)**:
  - **Naive $O(n^2)$**: `19.09 ms` (414 konflik)
  - **Grouping + Sort & Sweep $O(n \log n + k)$**: `2.68 ms` (414 konflik) — **7.1x lebih cepat**, 0 dependency eksternal.
- **Alasan**: Pada skala 600 jadwal/semester, setiap grup `(hari, ruangan)` rata-rata hanya berisi 4–8 jadwal sehingga Sort & Sweep sudah berjalan dalam hitungan ~2.7 ms. Interval Tree baru relevan untuk sistem booking multi-tahun atau solver yang menguji ribuan kandidat/detik.

### B. Hanya 2 Tipe Konflik & Half-Open Interval `[jam_mulai, jam_selesai)`
- Hanya melaporkan `room_conflict` dan `lecturer_conflict` (tidak melaporkan `time_overlap` karena dua kelas di ruangan & dosen berbeda pada jam sama adalah hal normal). Bila ruangan dan dosen keduanya sama saat overlap, **kedua konflik** dilaporkan.
- Menggunakan strict `<` (`a.jam_mulai < b.jam_selesai and b.jam_mulai < a.jam_selesai`) sehingga kelas *back-to-back* (mis. `08:00–09:40` dan `09:40–11:20`) tidak dianggap bentrok.

### C. Capacity Check & Pessimistic Locking Anti-Deadlock
- **Capacity Check**: Menggunakan `max(kelas.kuota, enrolled_count) <= ruangan.kapasitas` (tepat 40/40 diperbolehkan) agar di awal semester saat `enrolled_count == 0`, kelas berkuota 50 tetap ditolak masuk ruangan berkapasitas 40.
- **Deadlock Prevention**: `SchedulingService._save_schedule()` selalu mengunci baris dalam urutan tetap **`Ruangan` → `Dosen`** via `with_for_update()`, menjalankan query bentrok SQL (memakai composite index `(hari, ruangan_kode)` & `(hari, dosen_id)`), lalu melakukan `db.add()` **paling akhir** sebelum `commit()` untuk mencegah *SQLAlchemy autoflush self-conflict*.

## 3. Keterbatasan (Risks & Limitations)
1. Query deteksi bentrok saat ini belum memfilter `semester` aktif (akan disempurnakan bersama integrasi KRS penuh & Observer Pattern di Minggu 8).
2. Pengujian otomatis memakai SQLite in-memory yang mengabaikan `FOR UPDATE`; pengujian *concurrency* nyata tetap perlu diverifikasi pada MySQL InnoDB.
