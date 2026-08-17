# Order Pipeline

Food-delivery order pipeline: ingestion, a fulfillment engine against a flaky simulated downstream
system (restaurant + courier), and a live Kanban dashboard with manual step-through and automatic
load generation. Python, FastAPI, SQLAlchemy (async), Alembic, PostgreSQL, pytest, uv. Three
containers, one `docker compose up`.

## Run it

```bash
git clone <this repo>
cd OrderPipelineHomeTask
docker compose up --build
```
Open **http://localhost:8000/**. The dashboard starts fully paused and empty. Click **🍕 Place order**
then **Next →** on its card to step it manually, or **▶ Start** to let it run automatically.

| service                | port | purpose                                                    |
|-------------------------|------|-------------------------------------------------------------|
| `app`                  | 8000 | dashboard, ingestion API, pipeline workers, load generator |
| `downstream-simulator` | 8002 | simulated flaky restaurant + courier system                |
| `postgres`             | 5432 | orders + full transition history                           |

### Host-side tooling

`docker compose up` needs no `.env` - `docker-compose.yml` sets every container's env directly. For
running Alembic or the app locally against the dockerized services:
```bash
cp .env.example .env
docker compose up -d postgres downstream-simulator
uv sync
uv run alembic upgrade head
uv run uvicorn orderpipeline.app.main:app --reload --port 8000
```

## Drive load

**Manual**: 🍕 Place order → **Next →** on its card (`POST /api/orders/{id}/advance`, a real
downstream call) → **✕** cancels it immediately.

**Automatic**:
```bash
curl -X POST localhost:8000/api/control/start                                                            # steady 2/s
curl -X POST localhost:8000/api/control/pause                                                             # stop everything
curl -X POST localhost:8000/api/control/rate -H "Content-Type: application/json" -d '{"orders_per_second": 15}'
curl -X POST localhost:8000/api/control/rush -H "Content-Type: application/json" -d '{"rate": 20, "duration_seconds": 60}'
curl -X POST localhost:8000/api/control/rush/stop
curl localhost:8000/api/control/status
```
PowerShell: use `curl.exe`. A rush works from a standing start and keeps draining its backlog even
after its own timer ends.

## Trigger failures

- **Dashboard**: 🍳/🛵 toggle buttons force one system into/out of an outage on demand.
- **Kill a container**: `docker compose stop downstream-simulator` / `start` to bring it back.
- **Crash recovery**:
  ```bash
  docker compose kill -s SIGKILL app
  docker compose up -d app   # logs: "recovered N in-flight order(s) from postgres"
  ```
- Every downstream call also carries randomized latency/failure on its own - retries happen during
  normal operation without touching anything.

Check nothing was lost or double-processed:
```sql
SELECT order_id, to_status, COUNT(*) FROM order_events GROUP BY order_id, to_status HAVING COUNT(*) > 1; -- empty
SELECT status, COUNT(*) FROM orders GROUP BY status;
```
`docker compose exec postgres psql -U order_app -d order_pipeline -c "<query>"`

## Observe

- Dashboard (`/`) - Kanban board, throughput, downstream health, CPU/memory, recent activity, all live over one websocket.
- `GET /api/system/health` - db, queue depth, downstream latency, resource usage as JSON.
- `GET /health` - liveness probe (db only; ignores the simulator on purpose).
- `docker compose logs -f app` - every retry/failure/recovery, with order id.

## Test it

```bash
docker compose up -d postgres
uv sync
uv run pytest
```
or fully containerized: `docker compose -f docker-compose.yml -f docker-compose-tests.yaml run --build --rm tests`

## Architecture

```
load generator --> app <--> in-memory queue <--> N worker coroutines --> downstream-simulator
  (bg task)          |                                                   (flaky, manual outages)
                   postgres (orders, order_events - source of truth)
```
```
orderpipeline/
  common/                 db.py, models.py, state_machine.py, transitions.py, errors.py, response.py
  app/
    config.py             Settings (pydantic-settings) + get_settings()
    domain/                pipeline.py (advance_order), orders_service.py, state.py, schemas.py
    infrastructure/        downstream_client.py, load_generator.py, dashboard.py, broadcaster.py, worker_pool.py
    api/                   bootstrap.py (create_app), schemas.py, routers/, static/
  downstream_simulator/   main.py, chaos.py, config.py
```
Dependency direction: `domain` imports nothing from `api`/`infrastructure`; `infrastructure` may
import `domain`; `bootstrap.py` is the only place all three meet.

Order lifecycle: `placed → confirmed → preparing → ready → out_for_delivery → delivered`, with
`cancelled` (customer/operator stop) and `failed` (pipeline exhausted retries) as terminal exits.

## Key decisions

- **In-memory queue, not Redis.** Postgres is the source of truth; a crash just re-queries
  non-terminal orders on restart. Simpler for one process - doesn't scale past it.
- **Idempotency at two layers.** DB transitions apply only if the order is still at the expected
  status; the downstream simulator also caches results per `(order_id, action)`, so a retried call
  never repeats its side effect.
- **Bounded retries** (8 attempts, exponential backoff), tuned to outlast the simulator's outage
  windows - an order can still terminally fail if an outage runs long, by design.
- **Outages are manual-only** (`POST /admin/{system}/toggle`) - a background timer made demos
  unreproducible. Per-request latency/failure chance stays automatic.
- **One `SuccessResponse` model** for every `/api/*` response, success or error - one shape, one
  assert per test.
- **One `Settings` per service** (`pydantic-settings`, cached via `get_settings()`) instead of
  scattered `os.environ.get()` calls - a missing var fails fast with a typed error.

**Given more time:** a dead-letter path for exhausted retries; Grafana on top of existing metrics;
Redis Streams/Kafka if this needed to run on more than one machine.
