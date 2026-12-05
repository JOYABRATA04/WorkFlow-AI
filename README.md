# WorkFlow AI

WorkFlow AI is the DDL Labs internal knowledge assistant and workflow automation assignment. Phase 1 sets up the React/TypeScript dashboard, FastAPI service, MySQL schema, an embedded ChromaDB collection, CPU-based MiniLM embeddings, and a Gemini smoke check. Phase 2 adds employee profiles, demo sessions, leave balances and requests, and support tickets.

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

Set `MYSQL_PASSWORD` in `backend/.env`. Update `MYSQL_HOST` and `MYSQL_PORT` there if your local server uses a different address. The base schema creates the `system_metadata` table. Apply the Phase 2 migration and seed data as the database administrator. Existing Phase 1 workspaces can start with these two commands.

```sh
mysql -u root -p workflow_ai < database/migrations/002_business.sql
mysql -u root -p workflow_ai < database/seed.sql
```

The seed adds five fictional employees and leaves existing balances intact. It seeds the current year in Asia/Kolkata. If you want to test a request that spans two years, both years need balances.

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

## Phase 2 business API

The services run independently of Gemini. Use the **Authentication**, **Employees**, **Leave**, and **Tickets** sections of the [API docs](http://127.0.0.1:8000/docs), or call the endpoints under `/api/v1`.

| Method and path | Operation |
| --- | --- |
| `GET /auth/demo-employees` | List available fictional employee identities |
| `POST /auth/demo-login` | Get a bearer token using a demo identity, for example `{"employee_code":"EMP001"}` |
| `DELETE /auth/session` | Revoke the current bearer token |
| `GET /employees/me` | Read your profile and manager details |
| `GET /leave/balance` | Read your balances, optionally filtered by `year` and `leave_type` |
| `GET /leave/requests` | List your leave requests, optionally filtered by `status` |
| `POST /leave/requests` | Submit a confirmed leave request |
| `GET /tickets` | List your support tickets, optionally filtered by `status` |
| `POST /tickets` | Submit a confirmed support ticket |

Use the login token with Swagger’s **Authorize** button or as `Authorization: Bearer <token>`. Protected endpoints take employee identity from the session. Demo login switches among the fictional employees without passwords, and sessions expire after eight hours. Set `DEMO_LOGIN_ENABLED=false` to disable the demo login and demo session access.

Leave submissions require `leave_type`, ISO dates `start_date` and `end_date`, `reason`, and `confirmed: true`. Workdays are Monday through Friday in Asia/Kolkata. Both date endpoints must be workdays. Casual leave requires three workdays of notice, counting the request date if it is a workday and excluding the first day of leave. Pending and approved requests block overlaps across leave types. A pending request reserves its workdays against the balance for each affected year. Available days are total minus used and reserved days. Earned leave reports up to five available days as eligible for carry-forward. Public holidays and year-end transfers are outside the current leave rules.

Tickets require `category` (`it`, `hr`, `operations`), `priority` (`low`, `medium`, `high`, `urgent`), `subject`, `description`, and `confirmed: true`.

### Run the MySQL integration tests

The integration suite resets records in the dedicated `workflow_ai_test` schema. Create that schema after initializing the main database and grant the project user access to it. Run these statements as the MySQL administrator.

```sql
CREATE DATABASE IF NOT EXISTS workflow_ai_test
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE TABLE IF NOT EXISTS workflow_ai_test.system_metadata LIKE workflow_ai.system_metadata;
INSERT INTO workflow_ai_test.system_metadata (meta_key, meta_value)
VALUES ('schema_version', '1.0') ON DUPLICATE KEY UPDATE meta_key = 'schema_version';
GRANT SELECT, INSERT, UPDATE, DELETE
    ON workflow_ai_test.* TO 'workflow_user'@'127.0.0.1';
```

Apply the migration to the test database, then run the suite inside the virtual environment.

```sh
mysql -u root -p workflow_ai_test < database/migrations/002_business.sql
cd backend
source .venv/bin/activate
WORKFLOW_RUN_MYSQL_TESTS=1 python -m pytest -q
```

The tests cover bearer sessions, employee isolation, confirmed writes, date and balance validation, transaction rollback, and concurrent leave reservations.

## Restart the database in this workspace

The live Phase 1 check used the installed MySQL 9.5 server with its own data directory under `backend/storage/mysql-test` and a loopback listener on port 3307. The workspace's ignored `backend/.env` already points to this server. If the server has stopped, run this from the project root to restart it using the existing project data.

```sh
ddl_mysql_socket=$(mktemp -d /private/tmp/workflow-mysql.XXXXX)
mysqld --no-defaults --datadir="$PWD/backend/storage/mysql-test" \
  --socket="$ddl_mysql_socket/mysql.sock" --bind-address=127.0.0.1 \
  --port=3307 --skip-name-resolve --mysqlx=OFF
```

Keep that terminal open while FastAPI is running. On a fresh clone, use the MySQL setup above.
