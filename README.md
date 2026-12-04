# Threads Local Social Listening & Trend Intelligence

Local-first Social Listening dan Trend Intelligence Dashboard yang mengumpulkan percakapan Threads yang tersedia publik melalui Meta Official Threads API, mengidentifikasi topik trending, menemukan kata kunci terkait, dan menghasilkan wawasan statistik.

## Status

**Fase 1-8 (Backend) selesai — Fase 9-11 (Frontend & Automation) dalam pengembangan**

Backend (FastAPI + SQLite + SQLAlchemy 2 + Alembic) sudah berjalan hingga Fase 8 (Rule-based Summary). Frontend (Vue 3 + Vite + Bootstrap 5) saat ini hanya memiliki halaman Overview. Fase 9 (Dashboard Integration), Fase 10 (Automation/APScheduler), dan Fase 11 (Testing & Stability) sedang dikerjakan. Tidak ada dependensi cloud, GPU, atau layanan AI eksternal.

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

# Search a single keyword (manual)
curl -X POST http://127.0.0.1:8000/api/v1/keywords/1/search?max_posts=25

# Search all unsearched keywords (with budget)
curl -X POST http://127.0.0.1:8000/api/v1/keywords/search-all?request_budget=100

# List all search jobs
curl http://127.0.0.1:8000/api/v1/keywords/search-jobs

# Get search jobs for a keyword
curl http://127.0.0.1:8000/api/v1/keywords/1/search-jobs


## Keyword Search Expansion (Phase 5)

### Search Expansion Service

| Method | Fungsi |
|---|---|
| `search_keyword(keyword_id, max_posts, client)` | Cari satu kata kunci via Threads API |
| `search_all_keywords(request_budget, max_posts_per_keyword, throttle_delay, client)` | Cari semua keyword yang belum dicari |
| `create_search_job(keyword_id, status)` | Buat search job baru |
| `get_search_job(job_id)` | Ambil detail search job |
| `get_all_search_jobs(limit, offset)` | Daftar semua search job |
| `get_search_jobs_for_keyword(keyword_id)` | Daftar search job per kata kunci |

### Search Statuses (6 status)
`NOT_STARTED` → `QUEUED` → `RUNNING` → `COMPLETED` / `PARTIAL` / `FAILED`

### Fitur Search Expansion
- **Antrean pencarian**: Semua keyword yang belum dicari masuk ke antrean
- **Pelacakan status independen**: Setiap keyword memiliki status pencarian sendiri
- **Deduplikasi**: Post yang sudah ada tidak diimpor ulang (berdasarkan `external_id`)
- **Isolasi kegagalan**: Gagalnya satu keyword tidak menghentikan keyword lain
- **Request budget**: Batas jumlah request per operasi search-all
- **Throttling**: Jeda antar request untuk menghindari rate limit
- **Search history**: Semua search job disimpan dengan status dan timestamp

### Contoh Respons Search-All
```json
{
  "status": "COMPLETED",
  "total_keywords": 5,
  "searched_count": 5,
  "budget_remaining": 95,
  "results": [
    {
      "keyword_id": 1,
      "keyword": "teknologi",
      "job_id": 10,
      "status": "PARTIAL",
      "posts_collected": 0,
      "duplicates_skipped": 0,
      "message": "Search queued but no Threads API client available. Use import workflow."
    }
  ]
}
```

## Keyword Relationship Analysis (Phase 6)

### Relationship Service

| Method | Fungsi |
|---|---|
| `calculate_cooccurrence(commit)` | Hitung co-occurrence, Jaccard similarity, relationship strength |
| `build_graph(min_strength, max_nodes)` | Bangun NetworkX graph dari relationships |
| `graph_to_echarts(min_strength, max_nodes)` | Konversi ke format ECharts (nodes + edges) |
| `calculate_topic_clusters(G)` | Cluster topik via NetworkX connected components |
| `strength_classification(strength)` | Klasifikasi: strong/moderate/weak/very_weak |

### Relationship Endpoints

| Endpoint | Method | Keterangan |
|---|---|---|
| `/api/v1/relationships` | GET | Daftar hubungan kata kunci dengan filter `min_strength` |
| `/api/v1/relationships/graph` | GET | Graph dalam format ECharts (nodes + edges) |
| `/api/v1/relationships/graph/clusters` | GET | Topik clusters dari connected components |
| `/api/v1/relationships/calculate` | POST | Hitung dan simpan relationships ke database |
| `/api/v1/relationships/classification` | GET | Threshold klasifikasi strength |

### Metrik Hubungan

- **Co-occurrence count**: Jumlah postingan yang mengandung keduanya (kata kunci A dan B)
- **Document frequency (union)**: Jumlah postingan yang mengandung A atau B
- **Jaccard similarity**: J(A,B) = count(A ∩ B) / count(A ∪ B), rentang [0, 1]
- **Relationship strength**: Kombinasi Jaccard dengan log-scaling co-occurrence, rentang [0, 1]

### Klasifikasi Strength

| Klasifikasi | Threshold |
|---|---|
| strong | ≥ 0.7 |
| moderate | ≥ 0.4 |
| weak | ≥ 0.1 |
| very_weak | < 0.1 |

### Format ECharts Graph

- **Node size** merepresentasikan frekuensi kata kunci
- **Edge thickness** merepresentasikan relationship strength
- **Node color/category** merepresentasikan topic cluster

### Contoh Respons Graph
```json
{
  "nodes": [
    {"id": "1", "name": "teknologi", "value": 35, "frequency": 10, "cluster": 0},
    {"id": "2", "name": "politik", "value": 25, "frequency": 7, "cluster": 0}
  ],
  "edges": [
    {"source": "1", "target": "2", "value": 4, "cooccurrence_count": 3, "jaccard_score": 0.5, "relationship_strength": 0.65, "lineStyle": {"width": 4}}
  ],
  "stats": {
    "total_nodes": 4,
    "total_edges": 3,
    "message": "Graph with 4 keywords and 3 relationships"
  }
}
```

## National and Regional Trends (Phase 7)

### Trend Service

| Method | Fungsi |
|---|---|
| `get_national_trends(window, limit)` | Tren nasional untuk semua data tanpa filter regional |
| `get_regional_trends(region_id, window, limit)` | Tren regional untuk wilayah tertentu |
| `get_historical_timeline(keyword_id, window, num_periods, region_id)` | Timeline historis per kata kunci |
| `get_latest_trend_snapshots(region_id, limit)` | Snapshot tren terbaru dari database |
| `get_emerging_trends(window, limit)` | Tren klasifikasi EMERGING |
| `classify_trend(growth_rate, current_volume, min_volume)` | Klasifikasi: EMERGING/RISING/STABLE/DECLINING |
| `_calculate_growth_rate(current, previous)` | Growth rate dengan penanganan zero baseline |

### Trend Endpoints

| Endpoint | Method | Keterangan |
|---|---|---|
| `/api/v1/trends/national` | GET | Tren nasional (semua data, tanpa filter regional) |
| `/api/v1/trends/regional` | GET | Tren regional (per region_id) |
| `/api/v1/trends/regions` | GET | Daftar wilayah yang terkonfigurasi |
| `/api/v1/trends/emerging` | GET | Tren klasifikasi EMERGING |
| `/api/v1/trends/timeline` | GET | Timeline historis per kata kunci |
| `/api/v1/trends/snapshots` | GET | Snapshot tren terbaru |
| `/api/v1/trends/classification` | GET | Threshold klasifikasi trend |

### Time Windows (PLAN.md section 10.1)

| Window | Deskripsi |
|---|---|
| 1h | 1 jam |
| 6h | 6 jam |
| 24h | 24 jam |
| 7d | 7 hari |
| 30d | 30 hari |

### Trend Classification (PLAN.md section 10.3)

| Klasifikasi | Kondisi |
|---|---|
| EMERGING | Growth rate ≥ 50% atau emerging dari zero baseline dengan volume cukup |
| RISING | Growth rate ≥ 20% |
| STABLE | -20% < growth rate < 20% |
| DECLINING | Growth rate ≤ -20% |

### Growth Rate Formula (zero-baseline safe)

```
Growth Rate = ((Current - Previous) / Previous) * 100

Jika Previous = 0 dan Current = 0: return 0.0 (stable)
Jika Previous = 0 dan Current > 0: return None (emerging, tidak ada baseline)
```

### Contoh curl

```bash
# National trends
curl "http://127.0.0.1:8000/api/v1/trends/national?window=24h&limit=20"

# Regional trends
curl "http://127.0.0.1:8000/api/v1/trends/regional?region_id=1&window=24h"

# List regions
curl "http://127.0.0.1:8000/api/v1/trends/regions"

# Emerging trends
curl "http://127.0.0.1:8000/api/v1/trends/emerging?window=24h&limit=10"

# Historical timeline
curl "http://127.0.0.1:8000/api/v1/trends/timeline?keyword_id=1&window=1h&num_periods=7"

# Trend snapshots
curl "http://127.0.0.1:8000/api/v1/trends/snapshots?limit=50"

# Classification thresholds
curl "http://127.0.0.1:8000/api/v1/trends/classification"
```

### Penting: National vs Regional Dipisahkan

- Tren nasional menganalisis **semua** data tanpa filter regional
- Tren regional menganalisis hanya data yang terkait dengan `region_id` tertentu
- Keduanya **tidak dicampur** — scope selalu secara jelas ditandai
- Hasil mewakili dataset Threads yang terkumpul, bukan seluruh populasi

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
- ✅ **Phase 2:** Database models (15 tabel), import CSV/JSON, deduplikasi, post explorer
- ✅ **Phase 3:** Threads API OAuth, klien API, koleksi postingan, rate limiting
- ✅ **Phase 4:** NLP Indonesia (Sastrawi), penemuan kata kunci (TF-IDF + YAKE), top 20 ranking
- ✅ **Phase 5:** Keyword search expansion (antrean, status, dedup, throttling, isolasi kegagalan)
- ✅ **Phase 6:** Keyword relationship analysis (co-occurrence, Jaccard, NetworkX, ECharts graph)
- ✅ **Phase 7:** Tren nasional dan regional (time-window, growth rate, classification, timeline)
- ✅ **Phase 8:** Ringkasan berbasis aturan (summary_service.py, summary_routes.py, tes fasa 8 — backend siap, sudah ada UI di halaman Gathering Control & Settings)
- ✅ **Phase 9:** Integrasi dashboard (6 halaman Vue: Keyword, Relationships, Trends, Posts, Gathering, Settings; api.js lengkap; router diperbarui; build berhasil)
- ✅ **Phase 10:** Automasi (APScheduler) (scheduler dengan job store persisten, job locking, toggle otomatisasi, custom interval, tes 13 kasus — semua LULUS)
- ⏳ **Phase 11:** Testing dan stabilitas (tes backend 143 kasus semua LULUS; tes frontend Vitest belum dibuat)

## Catatan Keamanan

- Jangan commit file `.env` (sudah di `.gitignore`).
- Token akses Threads tidak pernah diekspos melalui API frontend.
- Aplikasi di-bind ke `localhost` saja (tidak exposed ke jaringan publik).

## Lisensi

Internal / Lokal.
