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

## PHASE 3 — THREADS API INTEGRATION ⏳ SEDANG BERJALAN

**Tujuan:** Integrasi Meta Official Threads API — OAuth, klien API, koleksi postingan, rate limiting, dan normalisasi respons.

### Tugas Phase 3 (menurut PLAN.md bagian 5)
1. Implement OAuth (Meta OAuth authorization + callback + token exchange)
2. Implement access token handling (expiration, refresh, validation, secure storage)
3. Implement permission validation (`threads_keyword_search`, dll.)
4. Implement Threads API client (HTTPX, timeout, retry with backoff)
5. Implement keyword search (authorized public keyword search)
6. Implement post collection
7. Implement reply collection where authorized
8. Implement rate limiting
9. Implement request logging

### Acceptance Criteria Phase 3
- User can authorize the application
- Token status is visible
- Permission status is visible
- API errors are handled safely
- Unauthorized endpoints are disabled
- No token is exposed to frontend
- Official API responses are normalized correctly

**Catatan dari PLAN.md bagian 3:** Jika API approval tidak tersedia, gunakan mocked HTTP responses untuk automated tests dan retain import-based workflow.

---

## Pekerjaan yang BELUM Selesai (Phase 4+)

- ❌ Phase 4: NLP (Sastrawi, scikit-learn, stemming, stopwords, TF-IDF, YAKE)
- ❌ Phase 5: Keyword search expansion
- ❌ Phase 6: Relationship analysis (NetworkX, Jaccard, ECharts graph)
- ❌ Phase 7: National and regional trends
- ❌ Phase 8: Rule-based summary
- ❌ Phase 9: Dashboard integration (halaman lain, chart, filter)
- ❌ Phase 10: Automation (APScheduler)
- ❌ Phase 11: Testing dan stabilitas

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
