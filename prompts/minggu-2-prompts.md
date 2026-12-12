# Kumpulan Prompt Engineering — Minggu 2 (Refinement & Skenario UML)

Dokumen ini mencatat rangkaian prompt iteratif yang digunakan selama Minggu 2 untuk menghasilkan Use Case Diagram, Sequence Diagram (PMB & Validasi KRS dengan *error handling / alternate flow*), menyinkronkan method dengan Class Diagram Minggu 1, serta menyusun Laporan Final UML.

---

## Prompt 6 — Generate Use Case Diagram (`v1` & Refinement `v2`)
> **Tujuan**: Memetakan fungsionalitas utama sistem akademik per aktor serta menandai relasi wajib (`<<include>>`) dan kondisional (`<<extend>>`).

```text
Anda adalah Senior Software Architect. Buat Use Case Diagram dalam format Mermaid (flowchart LR)
untuk sistem akademik SEVIMA-Mini dengan spesifikasi berikut:
- Aktor: Calon Mahasiswa, Mahasiswa, Dosen / Dosen PA, Admin Akademik, dan Sistem PMB.
- Use Case Utama: Daftar Kuliah / PMB, Isi / Pendaftaran KRS, Approve KRS, Input Nilai,
  Generate Transkrip, Kelola Jadwal Kuliah, Pembayaran SPP / Pendaftaran, dan Cetak Kartu Ujian.
- Tandai secara eksplisit relasi <<include>> (misal: Isi KRS <<include>> Validasi Prasyarat, SKS & Jadwal;
  Daftar Kuliah <<include>> Validasi Kelengkapan Berkas & Pembayaran; Generate Transkrip <<include>> Hitung IPK)
  dan relasi <<extend>> (misal: Revisi Berkas <<extend>> Daftar Kuliah; Tolak KRS <<extend>> Approve KRS;
  Cetak Kartu Ujian <<extend>> Approve KRS & Pembayaran Lunas).
```

---

## Prompt 7 — Generate Sequence Diagram PMB (dengan Alternate Flow)
> **Tujuan**: Memodelkan alur pendaftaran mahasiswa baru beserta penanganan kegagalan berkas dan kegagalan/kadaluarsa pembayaran.

```text
Buat Sequence Diagram dalam format Mermaid (sequenceDiagram) untuk proses Pendaftaran Mahasiswa Baru (PMB):
- Partisipan: CalonMahasiswa, SistemPMB, PaymentService, Database, NotificationService.
- Alur:
  1. CalonMahasiswa mengisi formulir (daftarPMB) dan unggah berkas (uploadBerkas).
  2. SistemPMB memvalidasi kelengkapan berkas (validasiKelengkapanBerkas).
     - alt Berkas tidak lengkap: kirim notifikasi revisi dan kembalikan error 400.
     - else Berkas lengkap: simpan data ke Database dan buat tagihan melalui PaymentService.buatTagihan.
  3. CalonMahasiswa membayar tagihan dan PaymentService memverifikasi pembayaran.
     - alt Pembayaran gagal/expired: batalkan pendaftaran (batalkanPendaftaran), update Database, kirim notifikasi.
     - else Pembayaran PAID: proses seleksi, konversi ke akun Mahasiswa (konversiKeMahasiswa via UserFactory),
       simpan ke Database, dan kirim notifikasi NIM & akun aktif.
```

---

## Prompt 8 — Generate Sequence Diagram Validasi KRS (Strategy Pattern & Error Handling)
> **Tujuan**: Memodelkan validasi KRS yang memanfaatkan `KRSValidator` (Strategy Pattern dari Minggu 1) beserta alur penolakan dan persetujuan Dosen PA.

```text
Buat Sequence Diagram dalam format Mermaid (sequenceDiagram) untuk proses validasi KRS:
- Partisipan: Mahasiswa, KRSController, KRSValidator, Database, NotificationService, DosenPA.
- Alur:
  1. Mahasiswa submit KRS melalui KRSController.ajukanKRS.
  2. KRSController mengambil data pembayaran, enrollment aktif, riwayat nilai, prasyarat, dan jadwal dari Database.
  3. KRSController memanggil KRSValidator.validateAll yang mengeksekusi 4 Strategy Rules:
     PrerequisiteValidationRule, MaxSKSValidationRule (maks 24 SKS), DuplicateEnrollmentRule,
     dan ScheduleConflictRule (cekJadwalBentrok).
  4. Gunakan blok alt / else:
     - Jika gagal validasi: simpan status tetap Draft dan kembalikan pesan error spesifik ke Mahasiswa.
     - Jika lulus validasi: simpan Enrollment dengan status 'Pending Approval' dan kirim notifikasi ke DosenPA.
  5. Sertakan blok alt / else untuk keputusan DosenPA (approveKRS vs tolakKRS) beserta notifikasi ke Mahasiswa.
```

---

## Prompt 9 — Audit & Sinkronisasi Antar Diagram (Class, Use Case, Sequence)
> **Tujuan**: Memastikan 100% konsistensi antara nama class, service, dan method yang dipanggil pada Sequence Diagram dengan definisi pada `diagrams/class-diagram.mmd`.

```text
Audit konsistensi antara diagrams/class-diagram.mmd, diagrams/usecase-diagram.mmd,
diagrams/sequence-pmb.mmd, dan diagrams/sequence-krs.mmd:
1. Identifikasi setiap partisipan dan method yang dipanggil pada Sequence Diagram
   namun belum terdaftar di Class Diagram (seperti SistemPMB, PaymentService, NotificationService,
   KRSController, Schedule.cekJadwalBentrok(), dan UserFactory.konversiKeMahasiswa()).
2. Perbarui diagrams/class-diagram.mmd agar seluruh pemanggilan method sinkron 100%
   tanpa membuat class mana pun menjadi God Object (>10 method).
3. Pastikan tidak ada circular dependency baru yang muncul setelah penambahan service layer.
```
