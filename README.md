# WorkFlow AI

WorkFlow AI is the DDL Labs internal knowledge assistant and workflow automation assignment. Phase 1 sets up the React/TypeScript dashboard, FastAPI service, MySQL schema, an embedded ChromaDB collection, CPU-based MiniLM embeddings, and a Gemini smoke check.

## Local prerequisites

Use Python 3.11, Node.js 22.12+ or a newer supported LTS, npm, and a local MySQL Community Server. MySQL 8.4 LTS is the target. The commands below use macOS shell syntax and start from the folder containing this README. Frontend packages go into `frontend/node_modules`, Python packages go into `backend/.venv`, and Chroma and model files go into `backend/storage`.

## 1. Set up Python

```sh
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip --no-cache-dir install -r requirements-lock.txt
python -m pip --no-cache-dir check
cp -n .env.example .env
cd ..
```

The lock file records the tested Python 3.11 environment. If a pinned wheel is unavailable on your platform, install from `requirements.txt` in the virtual environment and run the checks below.

## 2. Set up MySQL

Start your local MySQL server. Apply the schema as a database administrator from the project root.

```sh
mysql -u root -p < database/schema.sql
mysql -u root -p
```

Create the app user once from the MySQL prompt. Replace the example password with a unique local password.

```sql
CREATE USER 'workflow_user'@'127.0.0.1' IDENTIFIED BY 'replace-with-your-own-password';
GRANT SELECT, INSERT, UPDATE, DELETE
    ON workflow_ai.* TO 'workflow_user'@'127.0.0.1';
```

Set `MYSQL_PASSWORD` in `backend/.env`. Update `MYSQL_HOST` and `MYSQL_PORT` there if your local server uses a different address. Phase 1 creates the `system_metadata` table and its schema version row.

## 3. Configure Gemini for the optional live check

Use an [AI Studio API key](https://aistudio.google.com/apikey) from a project on the free plan. Set `GEMINI_API_KEY` in `backend/.env` and confirm the configured `LLM_MODEL` is offered to that project. The current default is `gemini-3.5-flash-lite`. The live check sends a short synthetic prompt. [Gemini pricing](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite)

## 4. Run FastAPI and React

From the project root, start FastAPI in one terminal.

```sh
cd backend
source .venv/bin/activate
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

From the project root in a second terminal, install and start the frontend.

```sh
cd frontend
cp -n .env.example .env
npm ci --cache .npm-cache
npm run dev
```

Open the [health dashboard](http://localhost:5173) and [FastAPI docs](http://127.0.0.1:8000/docs). The dashboard uses `GET /api/v1/health`, which returns HTTP 200 when MySQL and ChromaDB are ready and HTTP 503 with per-service status when either is unavailable. Model status on the dashboard reflects configuration. Run the smoke checks below to verify inference and API access.

## 5. Verify Phase 1

From `backend/` with the virtual environment activated, run the following. The first MiniLM check downloads model files. The Chroma check stores and queries three fictional policy snippets in an isolated test collection.

```sh
python -m pytest -q
python -m scripts.check_mysql
python -m scripts.check_embeddings
python -m scripts.check_chroma
# With a configured Gemini key from a free-plan project:
python -m scripts.list_models
python -m scripts.check_gemini
```

From `frontend/`, run the TypeScript and production build checks.

```sh
npm run build
```

The Phase 1 dashboard is for service readiness. Employee records, document ingestion, grounded chat, and confirmed workflows are subsequent phases.

## Restart the database in this workspace

The live Phase 1 check used the installed MySQL 9.5 server with its own data directory under `backend/storage/mysql-test` and a loopback listener on port 3307. The workspace's ignored `backend/.env` already points to this server. If the server has stopped, run this from the project root to restart it using the existing project data.

```sh
ddl_mysql_socket=$(mktemp -d /private/tmp/workflow-mysql.XXXXX)
mysqld --no-defaults --datadir="$PWD/backend/storage/mysql-test" \
  --socket="$ddl_mysql_socket/mysql.sock" --bind-address=127.0.0.1 \
  --port=3307 --skip-name-resolve --mysqlx=OFF
```

Keep that terminal open while FastAPI is running. On a fresh clone, use the MySQL setup above.
