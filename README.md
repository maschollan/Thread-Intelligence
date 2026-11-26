# Threads Local Social Listening & Trend Intelligence

Local-first Social Listening dan Trend Intelligence Dashboard yang mengumpulkan percakapan Threads yang tersedia publik melalui Meta Official Threads API, mengidentifikasi topik trending, menemukan kata kunci terkait, dan menghasilkan wawasan statistik.

## Status

**Phase 1 - Project Foundation** (saat ini)

Backend (FastAPI + SQLite + SQLAlchemy 2 + Alembic) dan Frontend (Vue 3 + Vite + Bootstrap 5) sudah berjalan. Tidak ada dependensi cloud, GPU, atau layanan AI eksternal.

## Teknologi

| Komponen | Teknologi |
|---|---|
| Frontend | Vue 3 + Vite |
| UI Framework | Bootstrap 5 |
| Charts | Apache ECharts |
| Backend | Python 3.12+ + FastAPI |
| Database | SQLite |
| ORM | SQLAlchemy 2 |
| Migration | Alembic |
| HTTP Client | HTTPX (phase selanjutnya) |
| Scheduler | APScheduler (phase selanjutnya) |
| NLP | Sastrawi + Scikit-learn (phase selanjutnya) |
| Testing | Pytest + Vitest |

## Struktur Project

```
threads-intelligence/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app + health check
│   │   ├── api/                 # API routes & dependencies
│   │   │   ├── routes/
│   │   │   │   ├── __init__.py  # Route aggregator (import, posts, dashboard)
│   │   │   │   ├── import_routes.py      # CSV/JSON import & preview
│   │   │   │   ├── post_routes.py        # Post explorer (list + detail)
│   │   │   │   └── dashboard_routes.py   # Dashboard overview stats
│   │   │   └── dependencies.py           # DB session dependency
│   │   ├── core/                # Config, logging, security
│   │   ├── database/            # SQLAlchemy session & base (SQLite WAL + FK)
│   │   ├── models/              # DB models (15 tables, Phase 2)
│   │   │   ├── source.py, post.py, reply.py
│   │   │   ├── keyword.py, keyword_batch.py, post_keyword.py
│   │   │   ├── keyword_relationship.py
│   │   │   ├── gathering_job.py, search_job.py
│   │   │   ├── region.py, post_location.py
│   │   │   ├── trend_snapshot.py, summary.py, setting.py
│   │   ├── schemas/             # Pydantic schemas (post, import)
│   │   ├── services/            # Business services
│   │   │   └── import_service.py   # CSV/JSON import + deduplication
│   │   ├── scheduler/           # APScheduler (Phase 10)
│   │   └── utils/               # Utilities
│   ├── migrations/              # Alembic
│   ├── tests/                   # Pytest (test_phase2_import.py)
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── main.js
│   │   ├── App.vue
│   │   ├── layouts/DefaultLayout.vue   # Sidebar + navbar
│   │   ├── pages/Overview.vue          # Halaman overview
│   │   ├── router/index.js
│   │   ├── services/api.js             # Komunikasi ke backend
│   │   └── ...
│   ├── package.json
│   └── vite.config.js
├── data/
│   └── database/                  # SQLite database (threads.db)
├── logs/
├── docs/
├── start.bat
├── stop.bat
├── README.md
├── PLAN.md
└── .gitignore
```

## Persyaratan

- Windows 10
- Python 3.12+ (terdeteksi: Python 3.13)
- Node.js 18+ (terdeteksi: Node.js 22)
- Git (opsional)

## Instalasi & Menjalankan

### 1. Clone / buka project
Pastikan Anda berada di folder `D:\Projectku\threadsku`.

### 2. Jalankan aplikasi
```bat
start.bat
```

`start.bat` akan:
1. Memeriksa instalasi Python dan Node.js.
2. Membuat virtual environment Python dan menginstal dependensi backend.
3. Menjalankan migrasi database Alembic.
4. Memulai FastAPI di `http://127.0.0.1:8000`.
5. Memasang dependensi frontend dan memulai Vue di `http://localhost:5173`.

### 3. Akses aplikasi
- Frontend: http://localhost:5173
- Backend API: http://127.0.0.1:8000
- API Docs (Swagger): http://127.0.0.1:8000/docs
- Health Check: http://127.0.0.1:8000/health

### 4. Menghentikan aplikasi
```bat
stop.bat
```

## Konfigurasi

Salin `backend/.env.example` menjadi `backend/.env` dan sesuaikan jika diperlukan:

```ini
DEBUG=True
DATABASE_URL=sqlite:///./data/database/threads.db
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
SECRET_KEY=change-me-in-production
```

## Health Check

Endpoint health check tersedia di:

```
GET http://127.0.0.1:8000/health
```

Respons contoh:
```json
{
  "status": "healthy",
  "service": "threads-intelligence-backend",
  "version": "1.0.0",
  "database": "sqlite"
}
```

## Database

Database SQLite disimpan di `data/database/threads.db`. Migrasi diatur oleh Alembic (`backend/migrations/`).

Untuk membuat migration baru:
```bat
cd backend
.venv\Scripts\activate.bat
alembic revision --autogenerate -m "deskripsi"
alembic upgrade head
```

## Database & Import (Phase 2)

Database SQLite menggunakan 15 tabel sesuai PLAN.md bagian 13:
`sources`, `posts`, `replies`, `keywords`, `keyword_batches`,
`post_keywords`, `keyword_relationships`, `gathering_jobs`, `search_jobs`,
`regions`, `post_locations`, `trend_snapshots`, `summaries`, `settings`.

Semua tabel menggunakan foreign key, unique constraint, dan index yang sesuai.
SQLite dijalankan dalam **WAL mode** dengan **foreign key enforcement** aktif.

### Import data (CSV / JSON)

Endpoint import tersedia di:
- `POST /api/v1/import/csv` — impor postingan dari file CSV
- `POST /api/v1/import/json` — impor postingan dari file JSON
- `POST /api/v1/import/preview/csv` — pratinjau CSV sebelum diimpor
- `POST /api/v1/import/preview/json` — pratinjau JSON sebelum diimpor

Fitur import:
- **Deduplikasi**: postingan dengan `external_id` yang sama tidak diimpor dua kali (termasuk duplikat dalam satu batch).
- **Validasi**: field `content` wajib diisi; baris yang tidak valid dilaporkan sebagai error.
- **Batas ukuran**: maksimal 50.000 baris per berkas untuk keamanan.
- Sumber default: otomatis membuat source "Import" jika belum ada.

Contoh curl:
```bash
curl -X POST http://127.0.0.1:8000/api/v1/import/csv -F "file=@data.csv"
```

### Post Explorer

Endpoint:
- `GET /api/v1/posts` — daftar postingan dengan paginasi dan filter (keyword, source_id, is_reply)
- `GET /api/v1/posts/{post_id}` — detail satu postingan

## Testing

Backend (Pytest):
```bat
cd backend
.venv\Scripts\activate.bat
pytest
```

Contoh uji Phase 2 sudah tersedia di `backend/tests/test_phase2_import.py` yang mencakup:
- Import CSV & JSON dengan deduplikasi
- Deteksi duplikat lintas format dan dalam satu batch
- Validasi konten kosong
- Pratinjau CSV
- Endpoint /posts dan /health

Frontend (Vitest):
```bat
cd frontend
npm test
```

## Fase Selanjutnya (menurut PLAN.md)

- **Phase 2:** Database models, import CSV/JSON, deduplikasi, post explorer.
- **Phase 3:** Threads API OAuth, klien API, koleksi postingan.
- **Phase 4:** NLP Indonesia (Sastrawi), penemuan kata kunci (TF-IDF + YAKE).
- **Phase 5-11:** Keyword expansion, analisis hubungan, tren, ringkasan, integrasi dashboard, automasi, testing.

## Catatan Keamanan

- Jangan commit file `.env` (sudah di `.gitignore`).
- Token akses Threads tidak pernah diekspos melalui API frontend.
- Aplikasi di-bind ke `localhost` saja (tidak exposed ke jaringan publik).

## Lisensi

Internal / Lokal.
