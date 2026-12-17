# Plateau · Zomato India sales intelligence

A scalable, responsive, full-stack analytics dashboard for restaurant sales across India's regions. Includes a working dashboard UI, REST API, indexed SQLite persistence, multi-city demo data, CSV ingestion/export, and interactive filters.

## Run locally

Requires Python 3.9+; no third-party packages required.

```bash
python3 server.py
```

Open <http://localhost:8000>. The first launch creates `data/sales.db` and seeds 5,600 representative orders covering 12 cities in 5 regions and 180 days. Data is synthetic and for demonstration; it is not affiliated with Zomato.

Configure with `PORT=8000`, `HOST=0.0.0.0`, and `DATABASE_PATH=/path/to/sales.db` environment variables. SQLite uses WAL mode and indexes for date and geographic filters. For production/high concurrency, point the data layer at managed PostgreSQL and put the API behind a load balancer.

## Deploy to Render

A `render.yaml` Blueprint is included. It provisions a Python web service and a 1 GB persistent disk mounted at `/var/data`, so the SQLite database and imported orders survive service restarts. The persistent disk requires a paid Render service plan; review current Render pricing before provisioning.

1. Push this repository to a GitHub repository you control.
2. In Render, choose **New → Blueprint** and connect that GitHub repository.
3. Select the branch containing this project and approve the resources from `render.yaml`.
4. Wait for the deploy to finish, then open the service URL. Verify `/api/health` responds with `{"ok": true, ...}`.

The first boot seeds synthetic demo orders if the database is empty. Uploaded order data is stored on the persistent disk. Keep the service URL and repository public only if you intend them to be public; add authentication before using non-demo/private business data. The included app currently has no login or access controls.

## API

- `GET /api/health` — health check
- `GET /api/dashboard?from=YYYY-MM-DD&to=YYYY-MM-DD&city=Delhi&region=North&cuisine=Biryani` — KPIs, timeline, city/cuisine breakdowns, restaurant ranking and filter options. Filters are optional.
- `GET /api/orders?limit=100&offset=0` — paginated order records; accepts the same filters.
- `POST /api/orders/import` — send CSV as `text/csv`; required columns: `order_date,city,region,state,restaurant,cuisine,order_value`; optional `discount,delivery_fee,rating,status,channel`.
- `GET /api/export` — CSV export; accepts the same filters.

## Structure

- `server.py` — threaded HTTP API, SQLite schema, seed data, aggregation and CSV endpoints
- `index.html`, `styles.css`, `app.js` — responsive dashboard and browser-side rendering
- `data/sales.db` — generated local database (ignored by Git)

## Production roadmap

Swap SQLite for PostgreSQL with Alembic migrations; place ingestion behind a queue (e.g. SQS/Kafka) and validate/idempotently upsert batches; add authentication/RBAC, tenant scoping, rate limits, structured logs/metrics, scheduled exports, and automated tests. Deploy stateless API replicas behind a reverse proxy and persist the database in managed storage.
