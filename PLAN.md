# PLAN.md
# THREADS LOCAL SOCIAL LISTENING & TREND INTELLIGENCE

**Project Type:** Local Web Application  
**Project Status:** Architecture Defined  
**Development Approach:** Incremental Development  
**Primary Language:** Python + JavaScript  
**Target OS:** Windows 10  
**Deployment:** Localhost Only

---

# 1. PROJECT VISION

Build a local-first Social Listening and Trend Intelligence Dashboard that collects publicly accessible Threads conversations through Meta's official Threads API, identifies trending topics, discovers related keywords, and generates statistical insights.

The application must answer:

1. What are people discussing on Threads?
2. What are the 20 most relevant keywords?
3. What conversations emerge from searching those keywords?
4. Which keywords and topics are related?
5. What topics are currently trending nationally?
6. What topics are trending in a selected region?
7. How are discussions changing over time?
8. What are the main conclusions supported by collected posts?

The application must operate locally without mandatory cloud infrastructure, external AI services, or dedicated GPU hardware.

# 2. FINAL ARCHITECTURE DECISIONS

All development must follow these decisions.

| Component | Technology |
|---|---|
| Frontend | Vue 3 + Vite |
| UI Framework | Bootstrap 5 |
| Charts | Apache ECharts |
| Backend | Python 3.12 + FastAPI |
| Database | SQLite |
| ORM | SQLAlchemy 2 |
| Migration | Alembic |
| HTTP Client | HTTPX |
| Scheduler | APScheduler |
| NLP | Sastrawi + Scikit-learn |
| Keyword Extraction | TF-IDF + YAKE |
| Graph Analysis | NetworkX |
| Graph Visualization | ECharts |
| Data Processing | Pandas |
| Testing | Pytest + Vitest |
| API Documentation | FastAPI OpenAPI |
| Deployment | Windows Localhost |

## 2.1 Fixed Project Decisions

- Data source: Official Threads API only.
- Geographic coverage: National and Regional.
- AI engine: None.
- Summarization: Extractive and statistical NLP.
- Gathering: Configurable scheduler.
- Storage: Local SQLite.
- Authentication: Meta OAuth.
- GPU: Not required.
- Cloud: Not required.

Do not introduce alternative technologies without a documented technical reason.

# 3. IMPORTANT DATA SOURCE CONSTRAINTS

## 3.1 Official Threads API

Use Meta's official Threads API.

Official documentation:
https://developers.facebook.com/docs/threads/

Official API collection:
https://www.postman.com/meta/threads/documentation/dht3nzz/threads-api

The application must use authorized endpoints and permissions.

### Data collection capabilities

Implement supported capabilities for:

1. Public keyword search.
2. TOP search.
3. RECENT search.
4. Post retrieval.
5. Reply retrieval where supported.
6. Current authenticated user information.
7. Pagination where supported by the specific endpoint.

### Important restrictions

- Do not use unofficial browser scraping.
- Do not automate Threads web login.
- Do not bypass access restrictions.
- Do not store user passwords.
- Do not assume access to personalized Home Feed.
- Do not assume access to all public posts.
- Do not assume all post replies are accessible.
- Respect Meta's API permissions and rate limits.

### Permission handling

The integration must distinguish between:

- Standard API access.
- Approved advanced access.
- Missing permissions.
- Expired access token.
- Invalid access token.
- Rate-limited requests.

The `threads_keyword_search` permission must be checked before enabling unrestricted public keyword discovery.

If permission is unavailable, show an explicit dashboard warning and keep import functionality available.

Do not silently replace official API functionality with unofficial scraping.

## 3.2 Initial Data Gathering Strategy

Because personal Home Feed access is not guaranteed through the official API, implement the following discovery workflow:

1. Use authorized public keyword search.
2. Use configured seed keywords.
3. Collect accessible matching posts.
4. Discover new keywords from collected content.
5. Search the discovered keywords.
6. Collect accessible replies.
7. Store all records locally.

The system must not claim that collected results represent the complete Threads platform.

# 4. SYSTEM ARCHITECTURE

Implement modular architecture.

```text
                  THREADS OFFICIAL API
                          |
                          v
                  DATA GATHERING
                          |
                          v
                   RAW DATA STORE
                          |
                          v
                 NORMALIZATION ENGINE
                          |
                          v
                  NLP PROCESSING
                          |
              +-----------+-----------+
              |                       |
              v                       v
        KEYWORD DISCOVERY       LOCATION DETECTION
              |                       |
              v                       v
        TOP 20 KEYWORDS         REGIONAL CONTEXT
              |
              v
        KEYWORD SEARCH
              |
              v
        DEDUPLICATION
              |
              v
        ANALYSIS ENGINE
              |
       +------+-------+--------+
       |              |        |
       v              v        v
   RELATIONSHIP     TREND    SUMMARY
    ANALYSIS       ANALYSIS  ENGINE
       |              |        |
       +--------------+--------+
                      |
                      v
                SQLITE DATABASE
                      |
                      v
                FASTAPI REST API
                      |
                      v
                 VUE DASHBOARD
```

All processing must be independent from the frontend.

The frontend must never call Threads API directly.

# 5. DATA GATHERING MODULE

Directory:

`backend/app/services/gathering/`

Components:

- threads_client.py
- oauth_service.py
- token_service.py
- post_collector.py
- reply_collector.py
- keyword_search.py
- gathering_manager.py
- rate_limiter.py

## 5.1 OAuth Authentication

Implement:

- Meta OAuth authorization.
- Authorization callback.
- Access token exchange.
- Token expiration handling.
- Long-lived token refresh where supported.
- Token validation.
- Secure local token storage.

Never expose access tokens through frontend responses.

Secrets must be excluded from Git.

## 5.2 Gathering Modes

### Manual Gathering

User clicks Start Gathering.

The backend creates a gathering job and executes the collection workflow.

### Automatic Gathering

APScheduler runs the collection according to user configuration.

Available configuration:

- Enabled/disabled.
- Interval in minutes.
- Start time.
- Search type.
- Maximum posts per keyword.
- Active seed keywords.
- Date range where supported.

### Custom Interval

The user must be able to configure:

- 5 minutes.
- 15 minutes.
- 30 minutes.
- 60 minutes.
- 120 minutes.
- Custom interval.

Validate minimum intervals and API request budgets.

Do not allow concurrent gathering jobs for the same collection scope.

## 5.3 Gathering Job Status

Supported statuses:

- PENDING
- RUNNING
- COMPLETED
- PARTIAL
- FAILED
- CANCELLED

Every job must record:

- Job ID.
- Start time.
- End time.
- Data source.
- Number of requests.
- Number of collected posts.
- Number of collected replies.
- Number of duplicates.
- Number of failed requests.
- Error details.

## 5.4 API Reliability

Implement:

- HTTP timeout.
- Retry with exponential backoff.
- Rate-limit detection.
- Request throttling.
- Token validation.
- Structured error logging.
- Safe cancellation.

Do not retry permanent authentication or permission errors indefinitely.

# 6. DATA PROCESSING

Directory:

`backend/app/services/processing/`

## 6.1 Normalization

Normalize all incoming data into a consistent internal format.

Required post fields:

- External ID.
- Username.
- Text.
- Timestamp.
- Permalink.
- Media type.
- Reply indicator.
- Quote indicator.
- Like count where available.
- Reply count where available.
- Source provider.
- Collection timestamp.

Optional fields must remain nullable.

Do not fabricate unavailable engagement metrics.

## 6.2 Cleaning

Processing steps:

1. Normalize text to lowercase for analysis.
2. Normalize whitespace.
3. Remove unnecessary URLs from NLP input.
4. Normalize repeated characters.
5. Remove irrelevant punctuation.
6. Remove Indonesian stopwords.
7. Apply stemming where appropriate.
8. Preserve hashtags.
9. Preserve meaningful named entities.
10. Preserve original content in database.

The original text must never be overwritten by cleaned text.

## 6.3 Deduplication

Use external post ID as the primary unique identifier.

A post discovered through multiple keyword searches must remain one post record.

Maintain separate keyword associations.

# 7. KEYWORD DISCOVERY

Directory:

`backend/app/services/keywords/`

Objective:

Extract 20 meaningful keywords from gathered posts and replies.

## 7.1 Extraction Methods

Use a combination of:

- TF-IDF.
- YAKE.
- Term frequency.
- Document frequency.
- Phrase extraction.
- Optional named-entity rules.

No LLM is permitted.

## 7.2 Keyword Ranking

Calculate a configurable relevance score using:

- Term frequency.
- Number of unique documents.
- TF-IDF score.
- Phrase relevance.

Do not rank solely by raw word frequency.

Remove:

- Common stopwords.
- Generic expressions.
- Non-informative words.
- Duplicate keyword variations.
- Irrelevant single-character tokens.

Support meaningful multi-word keywords.

## 7.3 Output

Each keyword must include:

- Keyword ID.
- Keyword.
- Frequency.
- Unique post count.
- Related reply count.
- Relevance score.
- First detected.
- Last detected.
- Search status.
- Historical frequency.

Default output: Top 20.

If fewer than 20 meaningful keywords exist, return the available results rather than generating artificial keywords.

# 8. KEYWORD SEARCH EXPANSION

Directory:

`backend/app/services/keywords/`

For every discovered keyword:

1. Create a search job.
2. Submit an authorized API request.
3. Collect matching posts.
4. Collect accessible replies.
5. Record the originating keyword.
6. Normalize incoming data.
7. Deduplicate.
8. Update keyword associations.
9. Update search statistics.

Each keyword must have an independent search status.

Supported statuses:

- NOT_STARTED
- QUEUED
- RUNNING
- COMPLETED
- PARTIAL
- FAILED

The user must be able to search one keyword manually.

Implement configurable request budgets and throttling.

A failed keyword search must not stop other keyword searches.

# 9. TOPIC RELATIONSHIP ANALYSIS

Directory:

`backend/app/services/relationships/`

Implement keyword co-occurrence analysis.

## 9.1 Relationship Rules

Two keywords are considered related when they appear in the same post or reply.

Calculate:

- Co-occurrence count.
- Document frequency.
- Jaccard similarity.
- Relationship strength.

Jaccard similarity:

`J(A,B) = count(A and B) / count(A or B)`

## 9.2 Graph Construction

Use NetworkX.

Node:
- Keyword.
- Frequency.
- Relevance score.
- Topic cluster.

Edge:
- Keyword A.
- Keyword B.
- Co-occurrence count.
- Similarity.
- Relationship strength.

## 9.3 Dashboard Visualization

Use ECharts Graph.

Node size represents keyword frequency.

Edge thickness represents relationship strength.

Node color represents topic cluster.

Interactions:

- Click node.
- Show related keywords.
- Show associated posts.
- Filter relationship strength.
- Filter topic cluster.
- Search keyword.

Do not display relationships without actual supporting data.

# 10. TREND INTELLIGENCE

Directory:

`backend/app/services/trends/`

Trend analysis must use historical data.

## 10.1 Time Windows

Support:

- 1 hour.
- 6 hours.
- 24 hours.
- 7 days.
- 30 days.

## 10.2 Trend Metrics

Calculate:

- Post volume.
- Reply volume.
- Engagement where available.
- Growth rate.
- Historical baseline.
- Unique author count where available.

Use consistent time windows when comparing historical values.

Example:

`Growth Rate = ((Current Volume - Previous Volume) / Previous Volume) * 100`

Handle zero baseline separately.

Do not show misleading infinite growth.

## 10.3 Trend Classification

- EMERGING
- RISING
- STABLE
- DECLINING

Classification thresholds must be configurable.

A high-volume keyword is not automatically a trending keyword.

Trending classification should consider recent growth and minimum observation volume.

## 10.4 National Trends

Analyze all collected records without a regional filter.

Display:

- National top topics.
- Top keywords.
- Topic growth.
- Discussion volume.
- Historical comparison.
- Related keywords.

The interface must clearly state that results represent the collected Threads dataset, not the entire Indonesian population or platform.

## 10.5 Regional Trends

Initial configured regions:

- Purwokerto.
- Banyumas.
- Central Java.

Allow adding more regions.

Use location context detection based on:

- City names.
- District names.
- Regional keywords.
- Named places.
- Location aliases.

A post may belong to multiple mentioned regions.

Distinguish:

- Explicit location mention.
- Contextual location match.
- Unclassified location.

Do not infer an author's physical location.

Regional results must display detection confidence and the method used.

# 11. RULE-BASED SUMMARY ENGINE

Directory:

`backend/app/services/summarization/`

No LLM, no Ollama, no external AI API.

Generate summaries using statistical and extractive NLP.

## 11.1 Summary Types

### General Summary

Summarize the most discussed topics.

### Top Five Trending Topics

For each topic, show:

- Topic name.
- Discussion volume.
- Growth rate.
- Most relevant keywords.
- Representative posts.

### Keyword Summary

Explain the context of each top keyword using representative posts.

### Relationship Summary

Describe relationships between keywords based on co-occurrence.

### Regional Summary

Summarize discussions associated with the selected geographic area.

### National Summary

Summarize overall national discussion patterns.

## 11.2 Summary Method

Use:

- Sentence scoring.
- TF-IDF.
- Keyword frequency.
- Representative sentence extraction.
- Topic grouping.
- Duplicate sentence filtering.

Summary must be generated from actual collected content.

Every summary must reference supporting post IDs.

Do not generate factual conclusions unsupported by source posts.

Do not describe statistical co-occurrence as proof of causation.

# 12. DASHBOARD DESIGN

Use Vue 3, Bootstrap 5, and ECharts.

Design principles:

- Modern analytics dashboard.
- Responsive layout.
- Dark/light mode.
- Sidebar navigation.
- Consistent spacing.
- Clear information hierarchy.
- No unnecessary animations.
- Fast rendering.

## 12.1 Overview

Display:

- Total posts.
- Total replies.
- Unique keywords.
- Gathering sessions.
- Last successful gathering.
- Current automation status.
- Top 20 keywords.
- National trending.
- Regional trending.
- Discussion timeline.
- Latest collected posts.

## 12.2 Keyword Explorer

Display:

- Keyword ranking.
- Frequency.
- Unique posts.
- Growth percentage.
- Relevance score.
- Search status.

Actions:

- Search keyword.
- View associated posts.
- View relationship graph.

## 12.3 Topic Relationship

Display:

- Interactive keyword graph.
- Topic clusters.
- Relationship strengths.
- Related post details.

## 12.4 Trend Intelligence

Provide two separate views:

NATIONAL:
- Top national trends.
- Emerging topics.
- Discussion timeline.
- Keyword growth.

REGIONAL:
- Selected region.
- Top regional trends.
- Location-related keywords.
- Discussion timeline.
- Representative posts.

Never mix regional and national statistics without clearly indicating the scope.

## 12.5 Post Explorer

Display:

- Post content.
- Author username.
- Timestamp.
- Available engagement metrics.
- Associated keywords.
- Replies.
- Original permalink.

Support filtering by date, keyword, and region.

## 12.6 Gathering Control

Display:

- API connection status.
- Permission status.
- Last gathering.
- Current job.
- Next scheduled job.
- Gathering history.

Buttons:

- Start Gathering.
- Stop Gathering.
- Discover Keywords.
- Search All 20 Keywords.
- Run Full Analysis.
- Auto Gathering ON/OFF.

Every button must invoke a real backend operation.

Disable actions that cannot currently execute and explain why.

## 12.7 Settings

Settings must include:

- Threads OAuth configuration.
- API permission status.
- Gathering interval.
- Maximum collection limits.
- Search type.
- Seed keywords.
- National monitoring settings.
- Regional monitoring settings.
- Trend thresholds.
- Database backup.
- Data retention settings.

# 13. DATABASE DESIGN

Use SQLite with SQLAlchemy 2.

Required tables:

## sources
- id
- name
- provider
- status
- created_at

## posts
- id
- external_id UNIQUE
- source_id
- username
- content
- cleaned_content
- permalink
- media_type
- is_reply
- created_at
- likes_count NULLABLE
- replies_count NULLABLE
- collected_at

## replies
- id
- external_id UNIQUE
- parent_post_id
- root_post_id
- username
- content
- cleaned_content
- created_at
- collected_at

## keywords
- id
- keyword
- normalized_keyword UNIQUE
- created_at

## keyword_batches
- id
- batch_type
- status
- started_at
- completed_at

## post_keywords
- id
- post_id
- keyword_id
- relevance_score
- batch_id

## keyword_relationships
- id
- keyword_a_id
- keyword_b_id
- cooccurrence_count
- jaccard_score
- relationship_strength
- calculated_at

## gathering_jobs
- id
- job_type
- status
- started_at
- completed_at
- total_requests
- total_collected
- total_duplicates
- error_message

## search_jobs
- id
- keyword_id
- status
- started_at
- completed_at
- total_results
- error_message

## regions
- id
- name
- parent_region_id
- region_type

## post_locations
- id
- post_id
- region_id
- confidence_score
- detection_method

## trend_snapshots
- id
- keyword_id
- region_id NULLABLE
- post_count
- reply_count
- engagement_count
- growth_rate
- captured_at

## summaries
- id
- summary_type
- region_id NULLABLE
- content
- source_post_ids
- generated_at

## settings
- id
- setting_key UNIQUE
- setting_value
- updated_at

Use appropriate indexes and foreign keys.

Use SQLite WAL mode and foreign key enforcement.

Store timestamps in UTC. Convert them to local time in the frontend.

Use Alembic migrations for schema changes.

# 14. BACKEND API STRUCTURE

Prefix: `/api/v1`

## Dashboard

GET /dashboard/overview

GET /dashboard/statistics

GET /dashboard/timeline

## Authentication

GET /auth/threads/connect

GET /auth/threads/callback

GET /auth/threads/status

POST /auth/threads/disconnect

## Gathering

POST /gathering/start

POST /gathering/stop

GET /gathering/status

GET /gathering/history

GET /gathering/{job_id}

## Keywords

GET /keywords

POST /keywords/discover

POST /keywords/{keyword_id}/search

POST /keywords/search-all

GET /keywords/{keyword_id}/posts

## Relationships

GET /relationships

GET /relationships/graph

## Trends

GET /trends/national

GET /trends/regional

GET /trends/emerging

GET /trends/timeline

## Posts

GET /posts

GET /posts/{post_id}

GET /posts/{post_id}/replies

## Summary

POST /summaries/generate

GET /summaries/latest

## Settings

GET /settings

PUT /settings

## Import and Export

POST /import/json

POST /import/csv

GET /export/posts

GET /export/keywords

GET /export/trends

All endpoints must have typed request and response schemas.

Implement pagination, validation, and consistent error responses.

Do not return access tokens through any API endpoint.

# 15. AUTOMATION ENGINE

Use APScheduler.

Scheduler configuration must persist across application restarts.

When the application starts:

1. Load scheduler settings.
2. Validate configuration.
3. Restore enabled jobs.
4. Check unfinished jobs.
5. Resume or mark stale jobs according to recovery rules.

## Default Schedule

Initial suggested configuration:

- Gathering: 60 minutes.
- Keyword discovery: 6 hours.
- Keyword expansion: after discovery.
- Relationship analysis: after expansion.
- Trend snapshots: 60 minutes.
- Summary generation: after successful analysis.

The user may change these settings from the dashboard.

## Job Dependencies

Gathering
  -> Processing
  -> Keyword Discovery
  -> Keyword Expansion
  -> Relationship Analysis
  -> Trend Analysis
  -> Summary Generation

A failed optional stage must not invalidate successfully collected data.

Implement persistent job records and execution locking.

Do not start overlapping executions.

# 16. PROJECT STRUCTURE

```text
threads-intelligence/
|
+-- backend/
|   +-- app/
|   |   +-- api/
|   |   |   +-- routes/
|   |   |   +-- dependencies.py
|   |   |
|   |   +-- core/
|   |   |   +-- config.py
|   |   |   +-- security.py
|   |   |   +-- logging.py
|   |   |
|   |   +-- database/
|   |   |   +-- session.py
|   |   |   +-- base.py
|   |   |
|   |   +-- models/
|   |   +-- schemas/
|   |   |
|   |   +-- services/
|   |   |   +-- gathering/
|   |   |   +-- processing/
|   |   |   +-- keywords/
|   |   |   +-- relationships/
|   |   |   +-- trends/
|   |   |   +-- geography/
|   |   |   +-- summarization/
|   |   |
|   |   +-- scheduler/
|   |   +-- utils/
|   |   +-- main.py
|   |
|   +-- migrations/
|   +-- tests/
|   +-- requirements.txt
|   +-- .env.example
|
+-- frontend/
|   +-- src/
|   |   +-- assets/
|   |   +-- components/
|   |   +-- layouts/
|   |   +-- pages/
|   |   +-- router/
|   |   +-- services/
|   |   +-- stores/
|   |   +-- App.vue
|   |   +-- main.js
|   |
|   +-- package.json
|
+-- data/
|   +-- database/
|   +-- imports/
|   +-- exports/
|   +-- backups/
|
+-- logs/
+-- docs/
|
+-- PLAN.md
+-- README.md
+-- .gitignore
+-- start.bat
+-- stop.bat
```

# 17. DEVELOPMENT ROADMAP

OpenCode must execute development in the following order.

## PHASE 1 - PROJECT FOUNDATION

Tasks:

1. Inspect development environment.
2. Initialize backend.
3. Initialize frontend.
4. Configure SQLite.
5. Configure SQLAlchemy.
6. Configure Alembic.
7. Create FastAPI application.
8. Create Vue application.
9. Create dashboard layout.
10. Implement backend health check.

Acceptance criteria:

- Backend starts successfully.
- Frontend starts successfully.
- Frontend can communicate with backend.
- Database initializes correctly.
- Migration runs successfully.
- No mandatory external service is required.

## PHASE 2 - DATABASE AND DATA IMPORT

Tasks:

1. Implement all initial database models.
2. Add foreign keys.
3. Add unique constraints.
4. Add indexes.
5. Implement CSV import.
6. Implement JSON import.
7. Implement deduplication.
8. Create post explorer.

Acceptance criteria:

- Import accepts valid datasets.
- Invalid records are reported.
- Duplicate posts are not inserted.
- Original content remains unchanged.
- Posts and replies can be inspected.
- All imported records have source information.

## PHASE 3 - THREADS API INTEGRATION

Tasks:

1. Implement OAuth.
2. Implement access token handling.
3. Implement permission validation.
4. Implement Threads API client.
5. Implement keyword search.
6. Implement post collection.
7. Implement reply collection where authorized.
8. Implement rate limiting.
9. Implement request logging.

Acceptance criteria:

- User can authorize the application.
- Token status is visible.
- Permission status is visible.
- API errors are handled safely.
- Unauthorized endpoints are disabled.
- No token is exposed to frontend.
- Official API responses are normalized correctly.

If API approval is unavailable, complete this phase using mocked HTTP responses for automated tests and retain the import-based workflow.

## PHASE 4 - NLP AND KEYWORD DISCOVERY

Tasks:

1. Implement Indonesian text cleaning.
2. Implement stopwords.
3. Implement stemming.
4. Implement TF-IDF.
5. Implement YAKE.
6. Implement keyword scoring.
7. Implement top 20 ranking.
8. Implement keyword batch history.

Acceptance criteria:

- Keyword extraction runs locally.
- Top 20 results are deterministic for identical inputs.
- Generic stopwords are excluded.
- Meaningful multi-word terms are supported.
- Fewer than 20 results are allowed when evidence is insufficient.
- Each keyword links to supporting posts.

## PHASE 5 - KEYWORD SEARCH EXPANSION

Tasks:

1. Implement search queue.
2. Search discovered keywords.
3. Track search status.
4. Save originating keyword.
5. Deduplicate search results.
6. Implement manual keyword search.
7. Implement search-all operation.

Acceptance criteria:

- All available keywords can enter the queue.
- Each search has independent status.
- Duplicate posts remain unique.
- Search failures do not terminate other jobs.
- API request limits are respected.
- Search history is available.

## PHASE 6 - RELATIONSHIP ANALYSIS

Tasks:

1. Implement co-occurrence.
2. Implement Jaccard similarity.
3. Implement relationship scoring.
4. Implement NetworkX graph.
5. Implement topic clustering.
6. Implement graph API.
7. Implement ECharts visualization.

Acceptance criteria:

- Relationship metrics are mathematically correct.
- No unsupported relationships are displayed.
- Node selection displays related posts.
- Graph filtering works.
- Empty graph states are handled.

## PHASE 7 - NATIONAL AND REGIONAL TRENDS

Tasks:

1. Implement time-window aggregation.
2. Implement trend snapshots.
3. Implement growth rate.
4. Implement trend classification.
5. Implement geographic dictionary.
6. Implement regional detection.
7. Implement national trend endpoint.
8. Implement regional trend endpoint.
9. Implement historical timeline.

Acceptance criteria:

- National and regional statistics are separated.
- Growth calculations handle zero baseline.
- Historical comparisons use consistent windows.
- Region classification provides confidence.
- Unknown locations remain unclassified.
- No author location is fabricated.
- Trends are based on actual historical records.

## PHASE 8 - RULE-BASED SUMMARY

Tasks:

1. Implement sentence scoring.
2. Implement extractive summarization.
3. Implement topic grouping.
4. Implement representative post selection.
5. Implement regional summaries.
6. Implement national summaries.
7. Add source references.

Acceptance criteria:

- Summaries are generated without external AI.
- Summaries are based on actual source content.
- Source post IDs are available.
- Duplicate sentences are removed.
- Empty datasets produce an appropriate message.
- No unsupported causal claims are generated.

## PHASE 9 - DASHBOARD INTEGRATION

Tasks:

1. Implement overview.
2. Implement keyword explorer.
3. Implement relationship explorer.
4. Implement trend intelligence.
5. Implement post explorer.
6. Implement gathering control.
7. Implement settings.
8. Connect all charts to actual APIs.
9. Add loading and error states.

Acceptance criteria:

- All statistics come from database records.
- All actions invoke backend functionality.
- Charts update after successful processing.
- Filters work.
- Empty states are meaningful.
- No production dummy data is displayed.

## PHASE 10 - AUTOMATION

Tasks:

1. Implement APScheduler.
2. Implement custom intervals.
3. Persist scheduler configuration.
4. Implement job locking.
5. Implement job history.
6. Implement restart recovery.
7. Implement manual trigger.
8. Implement automation toggle.

Acceptance criteria:

- Custom interval is saved.
- Scheduler survives application restart.
- Disabled jobs do not execute.
- Jobs do not overlap.
- Manual and automatic execution share the same service layer.
- Errors are recorded.
- A failed job does not corrupt previous data.

## PHASE 11 - TESTING AND STABILITY

Tasks:

1. Unit tests.
2. API integration tests.
3. Database tests.
4. NLP tests.
5. Trend calculation tests.
6. Scheduler tests.
7. Frontend tests.
8. Windows startup tests.
9. Backup and restore tests.

Acceptance criteria:

- Critical calculations have automated tests.
- Database constraints are enforced.
- API failure does not crash the application.
- Scheduler can recover after restart.
- No secrets are committed.
- Application can run without Ollama or a GPU.

# 18. TESTING REQUIREMENTS

Minimum test coverage targets:

| Module | Minimum tests |
|---|---:|
| Database | 10 |
| Data processing | 10 |
| Keyword discovery | 10 |
| Keyword search | 8 |
| Relationships | 8 |
| Trend analysis | 10 |
| Geographic detection | 8 |
| Summarization | 8 |
| Scheduler | 8 |
| API integration | 10 |

These are minimum test-case counts, not a substitute for meaningful assertions.

Important scenarios:

- Empty dataset.
- Duplicate post.
- Invalid timestamp.
- Missing engagement metrics.
- Multiple keyword associations.
- Zero previous trend volume.
- Unclassified geographic location.
- API timeout.
- Expired access token.
- Missing permission.
- Rate-limit response.
- Scheduler restart.
- Overlapping jobs.
- Failed keyword search.
- Partial data collection.

# 19. SECURITY AND LOCAL DATA MANAGEMENT

Requirements:

- Store tokens outside source code.
- Protect local secrets.
- Use `.env` for configuration.
- Add `.env` to `.gitignore`.
- Never log access tokens.
- Validate imported files.
- Limit import file sizes.
- Validate API inputs.
- Prevent arbitrary filesystem access.
- Keep local database backups.
- Provide database restore functionality.

The local application must not expose its backend to public networks by default.

Bind the development server to localhost.

# 20. PERFORMANCE REQUIREMENTS

Target environment:

- Windows 10.
- 32 GB RAM.
- Integrated AMD GPU.
- Limited dedicated VRAM.
- Less than 100 GB available storage.

Optimization:

- CPU-based NLP.
- SQLite indexing.
- Batch database writes.
- Pagination.
- Lazy loading.
- Limited concurrent API requests.
- Avoid loading the entire dataset into memory.
- Cache frequently requested dashboard statistics.
- Use incremental analysis where possible.

The application must remain functional without GPU acceleration.

# 21. APPLICATION STARTUP

Provide:

`start.bat`

Expected behavior:

1. Check Python installation.
2. Check Node.js installation.
3. Activate Python virtual environment.
4. Install dependencies if required.
5. Check database migration.
6. Start FastAPI.
7. Start Vue frontend.
8. Display local application URL.

Provide:

`stop.bat`

Stop application processes started by the project safely.

Provide a README with installation, configuration, API authorization, startup, shutdown, backup, and troubleshooting instructions.

# 22. DEFINITION OF DONE

The project is considered MVP complete when:

- Local application runs successfully.
- Frontend and backend communicate correctly.
- SQLite stores posts and replies.
- Official Threads OAuth works.
- API permission status is visible.
- Authorized public keyword search works.
- Data import works independently.
- Duplicate prevention works.
- System extracts up to 20 meaningful keywords.
- Keyword expansion works.
- Keyword relationships are calculated.
- National trend analysis works.
- Regional trend analysis works.
- Rule-based summaries work.
- Manual gathering works.
- Custom scheduled gathering works.
- Gathering logs are available.
- All dashboard statistics use actual records.
- Automated tests pass.
- Application works without GPU and external AI services.

# 23. OPENCODE DEVELOPMENT INSTRUCTIONS

OpenCode must follow these rules throughout implementation.

## General Rules

1. Read PLAN.md before starting any development task.
2. Inspect existing files before creating or modifying them.
3. Follow the established architecture.
4. Work incrementally by development phase.
5. Do not implement every phase in one operation.
6. Do not replace working code without justification.
7. Do not introduce unnecessary dependencies.
8. Do not create fake production statistics.
9. Do not hardcode API credentials.
10. Do not implement unofficial scraping.
11. Do not introduce LLM dependencies.
12. Do not make destructive database changes without migration and backup.
13. Write tests alongside implementation.
14. Update README when setup changes.
15. Report incomplete work honestly.

## Implementation Workflow

For every phase:

1. Read the relevant PLAN.md section.
2. Inspect the existing implementation.
3. Identify required files.
4. Create an implementation checklist.
5. Implement the smallest functional unit.
6. Run relevant tests.
7. Fix failures.
8. Review changed files.
9. Update project documentation.
10. Report completion and remaining limitations.

## Mandatory Completion Report

After each phase, provide:

- Implemented features.
- Files created.
- Files modified.
- Dependencies added.
- Database changes.
- Tests executed.
- Test results.
- Known limitations.
- Next recommended phase.

Do not claim a feature is complete if its acceptance criteria are not satisfied.

---

# FINAL DEVELOPMENT OBJECTIVE

Deliver a stable, local-first Threads Social Listening & Trend Intelligence application.

The system must transform authorized public conversations into structured information through:

DATA COLLECTION
→ KEYWORD DISCOVERY
→ KEYWORD EXPANSION
→ RELATIONSHIP ANALYSIS
→ NATIONAL & REGIONAL TREND DETECTION
→ RULE-BASED SUMMARIZATION
→ INTERACTIVE DASHBOARD

The primary objective is not simply collecting as many posts as possible, but producing reliable, traceable, and useful information from the data that can actually be accessed.