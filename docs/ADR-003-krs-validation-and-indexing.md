# Architecture Decision Record (ADR-003): Validasi KRS (Chain of Responsibility) & Optimasi Index SQL (Minggu 5)

**Status**: Accepted | **Tanggal**: Minggu 5 | **Lingkup**: Modul KRS (`matakuliah`, `prerequisite`, `krs`, `krs_detail`, `skala_nilai`, `KRSManager`, `Validator` Chain)

---

## 1. Konteks
Modul **KRS (Kartu Rencana Studi)** menerapkan 4 aturan bisnis kompleks: batas maksimal 24 SKS, kelulusan prasyarat semester sebelumnya (`nilai >= C`), larangan *double enrollment*, dan deteksi jadwal bentrok. Diperlukan keputusan arsitektur untuk: (a) strategi *fail-fast* vs *collect-all*, (b) urutan rantai validator, (c) perbandingan nilai prasyarat yang akurat, (d) deteksi bentrok jadwal yang adil untuk kelas *back-to-back*, dan (e) optimasi index query prasyarat.

## 2. Keputusan Arsitektur

### A. Fail-Fast (`add_course`) vs Collect-All (`validate_krs`)
- **`add_course()` menggunakan Fail-Fast** melalui Chain of Responsibility (`Validator.validate()`): rantai berhenti begitu menemukan pelanggaran pertama agar cepat dan tidak mengeksekusi query SQL prasyarat yang mahal jika validasi lokal (duplikasi / SKS) sudah gagal.
- **`validate_krs()` menggunakan Collect-All**: memanggil `validator.check()` langsung untuk setiap mata kuliah dalam KRS dan mengumpulkan seluruh pesan error unik agar mahasiswa dapat melihat semua masalah sekaligus sebelum *submit*.

### B. Urutan Rantai Validator (`Duplicate` → `SKS` → `Prerequisite` → `Conflict`)
- `DuplicateValidator` diletakkan paling awal karena *in-memory* (tanpa query DB tambahan) dan memberikan pesan error lebih tepat daripada batas SKS saat mahasiswa tak sengaja menambah MK yang sama.
- `SKSValidator` (`MAX_SKS = 24`, tepat 24 SKS diperbolehkan) di urutan ke-2 karena hanya menjumlahkan SKS di memori.
- `PrerequisiteValidator` (query SQL `NOT EXISTS`) dan `ConflictValidator` di urutan berikutnya. Seluruh validator diinjeksikan lewat constructor `KRSManager` (*Open/Closed Principle*).

### C. Bobot Numerik `skala_nilai` (Menghindari Jebakan String Compare)
- Perbandingan string `d.nilai >= 'C'` bersifat salah secara leksikografis (`'B' < 'C'` dan `'D' > 'C'`). Solusi: menyimpan lookup table `skala_nilai(huruf, bobot)` dan menyaring `s.bobot >= 2.0` serta `k.semester < :semester`.

### D. Interval Intersection Strict (`<`) untuk Jadwal Bentrok
- Rumus `a.hari == b.hari AND a.jam_mulai < b.jam_selesai AND b.jam_mulai < a.jam_selesai` menangkap *partial overlap*, *nested interval*, dan jam mulai identik, sekaligus mengizinkan kelas *back-to-back* (mis. 09:00–11:00 dan 11:00–13:30).

### E. Optimasi Composite Index & Bukti `EXPLAIN QUERY PLAN`
Urutan kolom composite index mengikuti prinsip **equality-first, range-last** (`uq_krs_nim_semester(nim, semester)`, `uq_krs_detail_krs_mk(krs_id, kode_mk)`, `PK prerequisite(kode_mk, kode_prasyarat)`):

```text
=== BEFORE INDEXING (Full Table Scan pada prerequisite & krs_detail) ===
(4, 0, 0, 'SCAN p')
(9, 0, 0, 'CORRELATED SCALAR SUBQUERY 1')
(16, 9, 0, 'SCAN d')
(21, 9, 0, 'SEARCH k USING INTEGER PRIMARY KEY (rowid=?)')

=== AFTER INDEXING (Seluruh akses memakai Index / Covering Index) ===
(4, 0, 0, 'SEARCH p USING COVERING INDEX pk_prereq (kode_mk=?)')
(9, 0, 0, 'CORRELATED SCALAR SUBQUERY 1')
(17, 9, 0, 'SEARCH k USING COVERING INDEX uq_krs_nim_semester (nim=? AND semester<?)')
(23, 9, 0, 'SEARCH d USING INDEX uq_krs_detail_krs_mk (krs_id=? AND kode_mk=?)')
```

## 3. Konsekuensi & Batasan
- **Positif**: Nol *full table scan* pada query prasyarat, bebas N+1 query, dan mudah menambah aturan baru (mis. `CekTunggakanValidator`) tanpa mengubah `KRSManager`.
- **Batasan**: Row lock `with_for_update()` pada `krs` saat `add_course` diabaikan oleh SQLite; verifikasi *concurrency* nyata tetap perlu dilakukan pada MySQL InnoDB.
