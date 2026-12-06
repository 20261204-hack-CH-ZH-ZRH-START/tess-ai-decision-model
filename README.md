# tess-ai-decision-model

Calibrated **`System-One` Clinical Router & Split-Conformal Abstention Model** for **Tess — The Trusted Vaccine Navigator** (Port `8084`).

Evaluates Swiss pharmacy counter, chat, and vaccination-booklet queries across `5` languages (`EN`, `ES`, `DE`, `FR`, `IT`) before downstream rule execution:

1. **Calibrated Intent & Scope Classification** grounded in frozen Swiss official sources (`D01`–`D05`, `T01`).
2. **Information-Gain Follow-Up Question Ranking** prioritizing outcome-changing clinical, cantonal (`26` cantons), and `KLV Art. 12a` (`2027-01-01`) insurance gates.
3. **Split-Conformal Nonconformity Scoring (`alpha = 0.05`)** with deterministic abstention (`abstain: true`, `verdict: "i_dont_know"`) and exact official verification links (`L01` Infovac, `L02` Swissmedicinfo, `L03` BAG Impfplan, `L04` BAG KLV Art. 12a, and Cantonal Pharmacist Offices) whenever queries exceed verified scope or booklet evidence is contradictory or unreadable.

## Architecture

Follows Clean Architecture (`src/`):

- `config.py`: Centralized environment loader (`Config.from_env()`).
- `domain/`: Zero-dependency clinical routing models, Swiss regulatory source/canton catalog (`D01`–`D05`, `T01`, `L01`–`L04`), split-conformal quantile math, and information-gain follow-up ranker.
- `application/`: `SystemOneService` orchestrating deterministic scope checks, booklet evidence validation, conformal scoring, optional semantic ambiguity calibration, and `POST /v1/calibrate` empirical coverage reports.
- `infrastructure/`:
  - `gemini_calibrator.py`: Optional `GOOGLE_API_KEY` semantic ambiguity scorer (never required for deterministic rule safety).
  - `calibration_benchmark.py`: Curated validation residual dataset for finite-sample split-conformal calibration.
  - `logging_redactor.py`: Structured JSON logger with automatic secret redaction.
- `interfaces/`: `http_app.py` (`FastAPI` + `uvicorn` HTTP service and framework-agnostic dispatcher).

## Prerequisites

- Python `3.12+` (`uv` recommended for lockfile management)
- Apple `container` CLI or Docker Engine with Docker Compose v2 for containerized local runs

## Configuration

Copy `.env.example` to `.env` before running locally:

```bash
cp .env.example .env
```

Key environment variables (all loaded exclusively via `src/config.py`):

| Variable | Example | Purpose |
|---|---|---|
| `TESS_HOST` | `0.0.0.0` | Bind address |
| `TESS_DECISION_MODEL_PORT` | `8084` | HTTP listen port |
| `SYSTEM_ONE_MODEL_ID` | `tess/System-One-Conformal-Router-v1` | Model card identifier |
| `CONFORMAL_ALPHA` | `0.05` | Target miscoverage rate (`95%` target coverage) |
| `BOOKLET_MIN_CONFIDENCE` | `0.55` | OCR confidence floor below which booklet entries trigger abstention |
| `BOOKLET_RELAY_CONFIDENCE` | `0.80` | Confidence threshold below which Booklet Relay confirmation is requested |
| `GEMINI_CALIBRATION_ENABLED` | `false` | Optional semantic ambiguity delta via Gemini REST API |
| `GOOGLE_API_KEY` | `replace-with-real-key` | Optional Gemini API key (strictly optional and redacted) |

## Running with Container Runtimes

> `docker-compose.yml` is for **local development orchestration only**; production deployments use Azure Container Apps.

### Docker Compose (Local Development)

```bash
cp .env.example .env
docker compose up --build -d
curl -fsS http://localhost:8084/healthz
```

### Apple `container` CLI (macOS)

```bash
cp .env.example .env
container build -t tess-ai-decision-model:dev -f Dockerfile .
container run --rm --env-file .env -p 8084:8084 tess-ai-decision-model:dev
```

## API Endpoints

- `GET /healthz`: Service health and conformal calibration readiness probe.
- `GET /v1/model/info`: Model card metadata, active conformal `q_hat` threshold, supported languages, and scope inventory.
- `POST /v1/systemone`: Evaluates counter/chat/booklet query (`text`, `language`, `canton`, `age`, `red_flags`, `extracted_doses`), returning calibrated intent, ranked follow-up questions, split-conformal score, and deterministic abstention + official verification links when out of scope or contradictory.
- `POST /v1/calibrate`: Runs finite-sample split-conformal calibration over validation residuals and returns an empirical coverage report.

## Development & Testing

Run the fast standard-library unit and protocol test suite:

```bash
python3 -m unittest discover -s tests -v
```
