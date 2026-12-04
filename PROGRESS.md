# PROGRESS.md — Threads Local Social Listening & Trend Intelligence

Catatan progres implementasi per fase (berdasarkan PLAN.md).

---

## PHASE 1 — PROJECT FOUNDATION ✅ SELESAI

**Tanggal:** 25-26 November 2026

### Tujuan
Membangun fondasi project: backend FastAPI, frontend Vue 3 + Vite, database SQLite dengan SQLAlchemy 2 dan Alembic, health check API, dan layout dashboard awal.

### Acceptance Criteria (semua terpenuhi & diuji)
| Criteria | Status | Bukti |
|---|---|---|
| Backend starts successfully | ✅ | Uvicorn berjalan di `http://127.0.0.1:8000` |
| Frontend starts successfully | ✅ | Vite dev server di `http://localhost:5173`, build produksi sukses |
| Frontend can communicate with backend | ✅ | `GET /health` via proxy mengembalikan JSON `{"status":"healthy",...}` |
| Database initializes correctly | ✅ | SQLite `threads.db` dibuat, WAL mode aktif |
| Migration runs successfully | ✅ | `alembic upgrade head` berhasil (tabel `alembic_version`) |
| No mandatory external service required | ✅ | Hanya SQLite lokal, tidak perlu cloud/GPU/Ollama/LLM |

### File yang Dibuat Phase 1

**Backend (`backend/`):**
```
backend/
├── app/
│   ├── main.py              # FastAPI app, health check /health, CORS
│   ├── api/
│   │   ├── __init__.py
│   │   ├── dependencies.py  # DB session dependency
│   │   └── routes/__init__.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py        # Pydantic Settings (.env)
│   │   ├── logging.py
│   │   └── security.py
│   ├── database/
│   │   ├── __init__.py
│   │   ├── session.py       # SQLAlchemy engine (SQLite WAL + FK), SessionLocal
│   │   └── base.py          # DeclarativeBase
│   ├── models/__init__.py
│   ├── schemas/__init__.py
│   ├── services/__init__.py
│   ├── scheduler/__init__.py
│   └── utils/__init__.py
├── migrations/
│   ├── alembic.ini
│   ├── env.py
│   └── script.py.mako
├── requirements.txt         # fastapi, uvicorn, sqlalchemy, alembic, pydantic-settings
├── .env.example
└── tests/
```

**Frontend (`frontend/`):**
```
frontend/
├── index.html
├── vite.config.js           # Proxy /api & /health ke backend port 8000
├── package.json             # Vue 3, Bootstrap 5, ECharts, axios, vue-router
└── src/
    ├── main.js
    ├── App.vue
    ├── layouts/DefaultLayout.vue   # Sidebar + navbar + router-view
    ├── pages/Overview.vue          # Halaman overview, statistik, health status
    ├── router/index.js             # Routing (Overview untuk Phase 1)
    └── services/api.js             # Axios instance, getHealth, getOverviewStats
```

**Root:**
- `start.bat` — Cek Python/Node, venv, install deps, Alembic, start FastAPI + Vue
- `stop.bat` — Hentikan proses uvicorn / node
- `README.md` — Instalasi, konfigurasi, startup, shutdown, health check, testing, roadmap
- `.gitignore`

### Dependency (Phase 1)
- fastapi==0.115.0, uvicorn[standard]==0.32.1, sqlalchemy==2.0.36, alembic==1.13.2, pydantic-settings==2.4.0
- Frontend: vue ^3.4.21, vue-router ^4.3.0, axios ^1.7.2, bootstrap ^5.3.3, echarts ^5.5.0, vue-echarts ^6.6.1

---

## PHASE 2 — DATABASE AND DATA IMPORT ✅ SELESAI

**Tanggal:** 26 November 2026

### Tujuan
Mengimplementasikan semua model database (15 tabel), foreign key, unique constraint, index, import CSV/JSON, deduplikasi, dan post explorer.

### Acceptance Criteria (semua terpenuhi & diuji)
| Criteria | Status | Bukti |
|---|---|---|
| Import accepts valid datasets | ✅ | CSV & JSON import berhasil via endpoint |
| Invalid records are reported | ✅ | Baris tanpa `content` dilaporkan sebagai error |
| Duplicate posts are not inserted | ✅ | `external_id` unik; duplikat di-skip (termasuk dalam batch yang sama) |
| Original content remains unchanged | ✅ | `content` disimpan asli, `cleaned_content` nullable & terpisah |
| Posts and replies can be inspected | ✅ | `GET /api/v1/posts` dengan paginasi dan filter |
| All imported records have source information | ✅ | Source default "Import" otomatis dibuat |

### Database Models (15 tabel)
`sources`, `posts`, `replies`, `keywords`, `keyword_batches`, `post_keywords`,
`keyword_relationships`, `gathering_jobs`, `search_jobs`, `regions`, `post_locations`,
`trend_snapshots`, `summaries`, `settings`

SQLite WAL mode + foreign key enforcement aktif. Alembic migration:
`backend/migrations/versions/7f8bfee370a9_phase_2_initial_database_models.py`

### File yang Dibuat Phase 2

**Model (`backend/app/models/`):**
`source.py`, `post.py`, `reply.py`, `keyword.py`, `keyword_batch.py`,
`post_keyword.py`, `keyword_relationship.py`, `gathering_job.py`, `search_job.py`,
`region.py`, `post_location.py`, `trend_snapshot.py`, `summary.py`, `setting.py`

**Skema (`backend/app/schemas/`):**
`post.py`, `import_schema.py`

**Service (`backend/app/services/`):**
`import_service.py` — CSV/JSON import + deduplikasi

**Routes (`backend/app/api/routes/`):**
`import_routes.py`, `post_routes.py`, `dashboard_routes.py`

**Test:**
`backend/tests/test_phase2_import.py` — 7 test, semua LULUS

### Dependency Baru Phase 2
- `python-multipart==0.0.9` (file upload)
- `httpx==0.27.2` (test client)
- `pytest==8.3.3` (testing)

---

## PHASE 3 — THREADS API INTEGRATION ✅ SELESAI

**Tanggal:** 30 November 2026

### Tujuan
Integrasi Meta Official Threads API — OAuth, klien API dengan HTTPX, koleksi postingan, rate limiting, dan normalisasi respons.

### Acceptance Criteria (semua terpenuhi & diuji)
| Criteria | Status | Bukti |
|---|---|---|
| User can authorize the application | ✅ | `/auth/threads/connect` menghasilkan authorization URL Meta OAuth |
| Token status is visible | ✅ | `/auth/threads/status` returns connected + permissions |
| Permission status is visible | ✅ | `api_permissions` table + status endpoint |
| API errors are handled safely | ✅ | `ThreadsApiError` with permanent/retry classification |
| Unauthorized endpoints are disabled | ✅ | 401 for missing/invalid token |
| No token is exposed to frontend | ✅ | Token encrypted at rest, never in API response |
| Official API responses are normalized correctly | ✅ | `ThreadsClient` normalizes Meta API responses |

### File yang Dibuat Phase 3

**Model (`backend/app/models/`):**
`oauth_token.py` — encrypted OAuth token storage
`api_permission.py` — API permission status tracking

**Service (`backend/app/services/`):**
`oauth_service.py` — OAuth token CRUD, encryption (Fernet), permission management
`gathering/__init__.py` — gathering package init
`gathering/threads_client.py` — Threads API client (HTTPX, retry/backoff, rate-limit, token exchange)

**Routes (`backend/app/api/routes/`):**
`auth_routes.py` — connect, callback, status, disconnect

### Dependency Baru Phase 3
- `cryptography==43.0.1` (token encryption at rest)
- `httpx==0.27.2` (Threads API HTTP client)
- `pytest-asyncio==0.24.0` (async testing)

### Test (11 test, semua LULUS)
`backend/tests/test_phase3_oauth.py` mencakup:
- OAuth token save/get/decrypt (terenkripsi at rest)
- Token expiry handling
- Token revocation
- Permission upsert and check
- ThreadsClient token exchange (mocked)
- ThreadsClient no-token error (401 permanent)
- ThreadsClient rate-limit retry (429 → retry → success)
- API routes: /auth/threads/status, /connect, /disconnect, /health

---

## PHASE 4 — NLP AND KEYWORD DISCOVERY ✅ SELESAI

**Tanggal:** 30 November 2026

### Tujuan
Implementasi NLP Indonesia (pembersihan teks, stopwords, stemming Sastrawi) dan penemuan kata kunci (TF-IDF + YAKE + pencarian frekuensi) dengan ranking top 20.

### Acceptance Criteria (semua terpenuhi & diuji)
| Criteria | Status | Bukti |
|---|---|---|
| Keyword extraction runs locally | ✅ | Sastrawi + scikit-learn + YAKE, semua lokal |
| Top 20 results are deterministic for identical inputs | ✅ | Test `test_discover_keywords_deterministic` |
| Generic stopwords are excluded | ✅ | 447+ Indonesian stopwords, `test_clean_for_nlp_removes_stopwords` |
| Meaningful multi-word terms are supported | ✅ | TF-IDF ngram_range=(1,3) for unigrams/bigrams/trigrams |
| Fewer than 20 results allowed when evidence is insufficient | ✅ | Test `test_discover_keywords_fewer_than_20_allowed` |
| Each keyword links to supporting posts | ✅ | `post_keywords` association table + `/keywords/{id}/posts` endpoint |

### File yang Dibuat Phase 4

**Processing services (`backend/app/services/processing/`):**
`text_cleaner.py` — Indonesian text normalization (lowercase, URL removal, punctuation, stopwords, stemming)
`stopwords.py` — 447+ Indonesian stopwords
`stemmer.py` — Sastrawi stemmer wrapper

**Keyword services (`backend/app/services/keywords/`):**
`__init__.py` — package init
`keyword_service.py` — TF-IDF + YAKE + term frequency combined scoring, top 20 ranking, DB persistence

**Schemas (`backend/app/schemas/`):**
`keyword.py` — KeywordResponse, KeywordDiscoveryRequest/Response

**Routes (`backend/app/api/routes/`):**
`keyword_routes.py` — POST /keywords/discover, GET /keywords, GET /keywords/{id}/posts, POST /keywords/{id}/search

**Tests:**
`backend/tests/test_phase4_keywords.py` — 18 test, semua LULUS

### Dependency Baru Phase 4
- `Sastrawi==1.0.1` — Indonesian stemmer
- `scikit-learn>=1.3,<1.7` — TF-IDF vectorization
- `yake==0.7.1` — Keyword extraction

---

## PHASE 5 — KEYWORD SEARCH EXPANSION ✅ SELESAI

**Tanggal:** 1 Desember 2026

### Tujuan
Implementasi pencarian kata kunci yang ditemukan melalui Threads API, dengan antrean pencarian, pelacakan status per kata kunci, deduplikasi, throttling, dan isolasi kegagalan.

### Acceptance Criteria (semua terpenuhi & diuji)
| Criteria | Status | Bukti |
|---|---|---|
| All available keywords can enter the queue | ✅ | `search_all_keywords` memproses semua keyword yang belum dicari |
| Each search has independent status | ✅ | 6 status: NOT_STARTED, QUEUED, RUNNING, COMPLETED, PARTIAL, FAILED |
| Duplicate posts remain unique | ✅ | `_associate_post_keyword` dengan flush + unique constraint |
| Search failures do not terminate other jobs | ✅ | `search_keyword` catch exception, record FAILED, continue |
| API request limits are respected | ✅ | `request_budget` parameter, throttle delay antar request |
| Search history is available | ✅ | `get_all_search_jobs`, `get_search_jobs_for_keyword`, `get_search_job` |

### File yang Dibuat / Dimodifikasi Phase 5

**Baru:**
```
backend/app/services/keywords/search_expansion_service.py
  - SearchExpansionService: create/get/update search jobs
  - search_keyword(): cari satu kata kunci via ThreadsClient
  - search_all_keywords(): cari semua keyword dengan budget + throttling
  - _normalize_and_save_posts(): normalisasi, simpan, deduplikasi post
  - _associate_post_keyword(): asosiasi post↔keyword tanpa duplikat
backend/tests/test_phase5_search_expansion.py — 22 test, semua LULUS
```

**Dimodifikasi:**
```
backend/app/services/keywords/__init__.py  — export SearchExpansionService
backend/app/api/routes/keyword_routes.py   — tambah route search
  POST /keywords/{id}/search
  POST /keywords/search-all
  GET /keywords/search-jobs
  GET /keywords/search-jobs/{job_id}
  GET /keywords/{id}/search-jobs
```

### Dependency Baru Phase 5
(Tidak ada — menggunakan dependency yang sudah ada: SQLAlchemy, httpx via ThreadsClient)

---

## PHASE 6 — RELATIONSHIP ANALYSIS ✅ SELESAI

**Tanggal:** 1 Desember 2026

### Tujuan
Implementasi analisis hubungan kata kunci (co-occurrence, Jaccard similarity, relationship strength) dengan NetworkX graph dan format ECharts untuk visualisasi.

### Acceptance Criteria (semua terpenuhi & diuji)
| Criteria | Status | Bukti |
|---|---|---|
| Relationship metrics are mathematically correct | ✅ | Jaccard formula verified: J(A,B) = count(A∩B)/count(A∪B) |
| No unsupported relationships are displayed | ✅ | Co-occurrence 0 pairs are skipped |
| Node selection displays related posts | ✅ | `/keywords/{id}/posts` endpoint returns associated posts |
| Graph filtering works | ✅ | `min_strength` and `max_nodes` query parameters |
| Empty graph states are handled | ✅ | Returns empty nodes/edges with informative message |

### File yang Dibuat Phase 6

**Baru:**
```
backend/app/services/relationships/__init__.py          — package init
backend/app/services/relationships/relationship_service.py
  - calculate_cooccurrence(): hitung co-occurrence, Jaccard, strength
  - build_graph(): bangun NetworkX graph dari relationships
  - graph_to_echarts(): konversi ke format ECharts (nodes + edges)
  - calculate_topic_clusters(): cluster topik via connected components
  - strength_classification(): klasifikasi strong/moderate/weak/very_weak
backend/app/api/routes/relationship_routes.py
  GET /relationships                  — daftar hubungan dengan filter min_strength
  GET /relationships/graph            — graph dalam format ECharts
  GET /relationships/graph/clusters   — topik clusters
  POST /relationships/calculate       — hitung dan simpan relationships
  GET /relationships/classification   — threshold klasifikasi strength
backend/tests/test_phase6_relationships.py — 21 test, semua LULUS
```

### Dependency Baru Phase 6
- `networkx==3.3` — Graph analysis dan connected components

---

## PHASE 7 — NATIONAL AND REGIONAL TRENDS ✅ SELESAI

**Tanggal:** 1 Desember 2026

### Tujuan
Implementasi analisis tren nasional dan regional: time-window aggregation, trend snapshots, growth rate (dengan penanganan zero baseline), trend classification (EMERGING/RISING/STABLE/DECLINING), geographic detection, dan historical timeline.

### Acceptance Criteria (semua terpenuhi & diuji)
| Criteria | Status | Bukti |
|---|---|---|
| National and regional statistics are separated | ✅ | `/trends/national` vs `/trends/regional` — scope clearly labeled |
| Growth calculations handle zero baseline | ✅ | `_calculate_growth_rate` returns None for zero-previous, 0.0 for zero-zero |
| Historical comparisons use consistent windows | ✅ | Same window size for current and previous periods |
| Region classification provides confidence | ✅ | `PostLocation.confidence_score` + `detection_method` |
| Unknown locations remain unclassified | ✅ | Posts without PostLocation are not attributed to any region |
| No author location is fabricated | ✅ | Trends based on actual PostLocation associations only |
| Trends are based on actual historical records | ✅ | All calculations from Post/Reply collected_at timestamps |

### File yang Dibuat Phase 7

**Baru:**
```
backend/app/services/trends/__init__.py          — package init
backend/app/services/trends/trend_service.py
  - TrendService: trend calculation engine
  - get_national_trends(): national trends per time window
  - get_regional_trends(): regional trends per time window
  - get_historical_timeline(): multi-period historical timeline
  - get_latest_trend_snapshots(): latest snapshots from DB
  - get_emerging_trends(): EMERGING classification trends
  - _calculate_growth_rate(): zero-baseline-safe growth calculation
  - classify_trend(): EMERGING/RISING/STABLE/DECLINING classification
backend/app/api/routes/trend_routes.py
  GET /trends/national        — national trending keywords
  GET /trends/regional        — regional trending keywords
  GET /trends/regions         — list configured regions
  GET /trends/emerging        — emerging trends
  GET /trends/timeline        — historical timeline per keyword
  GET /trends/snapshots       — latest trend snapshots
  GET /trends/classification  — trend classification thresholds
backend/tests/test_phase7_trends.py — 35 test, semua LULUS
```

**Dimodifikasi:**
```
backend/app/models/keyword.py     — + frequency, historical_frequency columns
backend/app/schemas/keyword.py    — + frequency, historical_frequency fields
backend/app/api/routes/__init__.py — register trend_router
backend/migrations/versions/c6744f1fd772_phase_7_add_frequency_columns_to_.py
```

### Dependency Baru Phase 7
(Tidak ada — menggunakan dependency yang sudah ada)

---

- ✅ Phase 8: Rule-based summary (backend sudah terimplementasi: summary_service.py, summary_routes.py, tes fasa 8 ada — diperbarui 02 Desember 2026)
- ✅ Phase 9: Dashboard integration (6 halaman frontend: KeywordExplorer, RelationshipExplorer, TrendIntelligence, PostExplorer, GatheringControl, Settings; api.js lengkap; router diperbarui; build berhasil)
- ✅ Phase 10: Automation (APScheduler) (scheduler_service.py, automation_service.py, jobs.py, gathering_routes.py, automation_routes.py, register di main.py & routes/__init__.py, tes fasa 10: 13 kasus semua LULUS)
- ⏳ Phase 11: Testing dan stabilitas (tes backend fasa 2–10 ada: 143 kasus semua LULUS; belum ada tes frontend Vitest)


---

## Environment

| Komponen | Versi |
|---|---|
| OS | Windows 10 Build 19045 |
| Python | 3.13.0 |
| Node.js | v22.23.2 |
| npm | 10.9.8 |
| Git | 2.55.0 |

---

## Cara Menjalankan

```bat
start.bat
```
- Backend (FastAPI): http://127.0.0.1:8000
- API Docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/health
- Frontend (Vue): http://localhost:5173

```bat
stop.bat
```
