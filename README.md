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

Contoh uji sudah tersedia:
- `backend/tests/test_phase2_import.py` — 7 test (import, dedup, API)
- `backend/tests/test_phase3_oauth.py` — 11 test (OAuth, Threads client, API)
- `backend/tests/test_phase4_keywords.py` — 18 test (NLP, keyword discovery)

Semua 36 test lulus.

Frontend (Vitest):
```bat
cd frontend
npm test
```

## NLP & Keyword Discovery (Phase 4)

### NLP Services

| Service | File | Keterangan |
|---|---|---|
| Text Cleaner | `app/services/processing/text_cleaner.py` | Lowercase, hapus URL, normalisasi whitespace, hapus tanda baca, hapus stopwords |
| Stopwords | `app/services/processing/stopwords.py` | 447+ stopwords Bahasa Indonesia |
| Stemmer | `app/services/processing/stemmer.py` | Wrapper Sastrawi untuk stemming Indonesia |

### Keyword Discovery Endpoints

| Endpoint | Method | Keterangan |
|---|---|---|
| `/api/v1/keywords/discover` | POST | Temukan kata kunci dari semua postingan dan balasan (TF-IDF + YAKE + TF) |
| `/api/v1/keywords` | GET | Daftar kata kunci dari database |
| `/api/v1/keywords/{keyword_id}/posts` | GET | Postingan yang terkait dengan kata kunci |
| `/api/v1/keywords/{keyword_id}/search` | POST | Buat search job untuk kata kunci (Phase 5 placeholder) |

### Metode Ekstraksi Kata Kunci

- **TF-IDF**: Menggunakan `TfidfVectorizer` dari scikit-learn dengan ngram_range=(1,3) untuk mendukung kata kunci multi-kata
- **YAKE**: Yet Another Keyword Extractor dengan parameter bahasa Indonesia
- **Term Frequency**: Frekuensi kata dasar sebagai baseline
- **Combined Scoring**: Bobot gabungan (TF-IDF 50%, YAKE 30%, TF 20%) untuk relevance score akhir

### Contoh curl

```bash
# Discover keywords
curl -X POST http://127.0.0.1:8000/api/v1/keywords/discover \
  -H "Content-Type: application/json" \
  -d '{"top_n": 20, "batch_type": "discovery"}'

# List keywords
curl http://127.0.0.1:8000/api/v1/keywords?limit=10

# Get posts for a keyword
curl http://127.0.0.1:8000/api/v1/keywords/1/posts


## Authentication & Threads API (Phase 3)

### OAuth Endpoints

| Endpoint | Method | Keterangan |
|---|---|---|
| `/api/v1/auth/threads/connect` | GET | Mulai alur OAuth Meta, dapatkan authorization URL |
| `/api/v1/auth/threads/callback` | GET | Callback OAuth, tukarkan code dengan access token |
| `/api/v1/auth/threads/status` | GET | Status token + permission (token tidak diekspos) |
| `/api/v1/auth/threads/disconnect` | POST | Cabut / nonaktifkan token |

### Konfigurasi OAuth

Salin `backend/.env.example` menjadi `backend/.env` dan isi:
```ini
THREADS_APP_ID=your_app_id
THREADS_APP_SECRET=your_app_secret
THREADS_REDIRECT_URI=http://localhost:8000/api/v1/auth/threads/callback
```

Dapatkan `THREADS_APP_ID` dan `THREADS_APP_SECRET` dari [Meta Developer Portal](https://developers.facebook.com/).

### Keamanan
- Access token disimpan **terenkripsi** di database (Fernet symmetric encryption)
- Token **tidak pernah** dikembalikan melalui API response ke frontend
- Token dicek kesiapannya dan kedaluwarsa sebelum setiap request API


## Fase Selanjutnya (menurut PLAN.md)

- ✅ **Phase 1:** Project foundation (FastAPI, Vue 3, SQLite, Alembic, health check, dashboard layout)
- ✅ **Phase 2:** Database models (17 tabel), import CSV/JSON, deduplikasi, post explorer
- ✅ **Phase 3:** Threads API OAuth, klien API, koleksi postingan, rate limiting
- ✅ **Phase 4:** NLP Indonesia (Sastrawi), penemuan kata kunci (TF-IDF + YAKE), top 20 ranking
- ⏳ **Phase 5:** Keyword search expansion
- ⏳ **Phase 6:** Analisis hubungan (NetworkX, Jaccard, ECharts graph)
- ⏳ **Phase 7:** Tren nasional dan regional
- ⏳ **Phase 8:** Ringkasan berbasis aturan
- ⏳ **Phase 9:** Integrasi dashboard (halaman lain, chart, filter)
- ⏳ **Phase 10:** Automasi (APScheduler)
- ⏳ **Phase 11:** Testing dan stabilitas

## Catatan Keamanan

- Jangan commit file `.env` (sudah di `.gitignore`).
- Token akses Threads tidak pernah diekspos melalui API frontend.
- Aplikasi di-bind ke `localhost` saja (tidak exposed ke jaringan publik).

## Lisensi

Internal / Lokal.
