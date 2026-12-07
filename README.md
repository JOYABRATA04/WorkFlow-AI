# WorkFlow AI

WorkFlow AI is the DDL Labs internal knowledge assistant and workflow automation assignment. Phase 1 sets up the React/TypeScript dashboard, FastAPI service, MySQL schema, an embedded ChromaDB collection, CPU-based MiniLM embeddings, and a Gemini smoke check. Phase 2 adds employee profiles, demo sessions, leave balances and requests, and support tickets. Phase 3 adds document ingestion and cited knowledge retrieval. Phase 4 adds grounded chat and controlled tools. Phase 5 adds confirmed leave and ticket workflows. Phase 6 integrates the employee and admin web interface.

## Architecture overview

- **Web interface.** The React and TypeScript workspace calls FastAPI for chat, document management, employee requests, and admin activity. FastAPI uses the bearer session to identify the active employee and checks the employee's role on admin routes. [Frontend](frontend/src) · [API routes](backend/app/routes)
- **Data and retrieval.** MySQL stores employee records, workflow state, chat history, audit logs, and document versions and passages. The ingestion service parses uploads and embeds the chunks locally with MiniLM through ONNX Runtime. ChromaDB stores the vectors for similarity search. MySQL activates a new document version after indexing succeeds. [Database schema and migrations](database) · [RAG code](backend/app/rag)
- **Chat and workflow.** The FastAPI chat service passes recent conversation context to Gemini. Gemini selects validated tools and references from the current turn, and the server renders cited policy passages and employee records. The chat can stage a leave or ticket proposal. A separate, authenticated confirmation request revalidates it and commits the business record and any manager email draft. [Agent code](backend/app/agent) · [Workflow service](backend/app/services/workflow.py)

## Local prerequisites

Use Python 3.11, Node.js 22.12+ or a newer supported LTS, npm, and a local MySQL Community Server. MySQL 8.4 LTS is the target. The commands below use macOS shell syntax and start from the folder containing this README. Frontend packages go into `frontend/node_modules` and Python packages go into `backend/.venv`. MySQL runs independently. The project keeps the local vector index and embedding model in `backend/storage`.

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

Use your existing MySQL server. Copy `backend/.env.example` to `backend/.env` if needed, then fill in the connection settings for your existing database and MySQL account.

```dotenv
ENGINE=mysql
NAME=workflow_ai
USER=workflow_user
PASSWORD=
HOST=127.0.0.1
PORT=3306
```

`ENGINE` also accepts `mysql+pymysql` or `django.db.backends.mysql`. Edit the short keys in `backend/.env` so macOS shell variables like `USER` can't override them. Existing `MYSQL_*` keys still work. To check the connection and schema, run `./.venv/bin/python -m scripts.check_mysql` from `backend/`.

For a new, dedicated `workflow_ai` database, apply the schema as a database administrator from the project root.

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

Update `PASSWORD` in `backend/.env` with your app account's password. The base schema creates the `system_metadata` table. Apply the Phase 2 migration and seed data as the database administrator. Existing Phase 1 workspaces can start with these two commands.

```sh
mysql -u root -p workflow_ai < database/migrations/002_business.sql
mysql -u root -p workflow_ai < database/seed.sql
```

Apply the document, chat, and workflow migrations after the business schema. Existing Phase 4 workspaces can apply the workflow migration directly.

```sh
mysql -u root -p workflow_ai < database/migrations/003_documents.sql
mysql -u root -p workflow_ai < database/migrations/004_chat.sql
mysql -u root -p workflow_ai < database/migrations/005_workflow.sql
```

The seed adds five fictional employees and leaves existing balances intact. It seeds the current year in Asia/Kolkata. If you want to test a request that spans two years, both years need balances.

## 3. Configure Gemini for live chat

**Live Assistant chat requires a valid Gemini API key.** Set `GEMINI_API_KEY` in `backend/.env` and confirm that your project can use the configured `LLM_MODEL`. The default is `gemini-3.5-flash-lite`. [Get an AI Studio API key](https://aistudio.google.com/apikey) · [Gemini pricing](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite)

The standalone Gemini smoke check is optional and sends a short synthetic prompt to verify the key and model. Document indexing, direct knowledge search, and the business APIs run independently of Gemini.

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

Open the [WorkFlow AI workspace](http://localhost:5173) and [FastAPI docs](http://127.0.0.1:8000/docs). The workspace's **System status** page uses `GET /api/v1/health`, which returns HTTP 200 when MySQL and ChromaDB are ready and HTTP 503 with per-service status when either is unavailable. Model status on the dashboard reflects configuration. Run the smoke checks below to verify inference and API access.

## 5. Verify Phase 1

From `backend/` with the virtual environment activated, run the following. The first MiniLM check downloads model files. The Chroma check stores and queries three fictional policy snippets in an isolated test collection.

```sh
python -m pytest -q
python -m scripts.check_mysql
python -m scripts.check_embeddings
python -m scripts.check_chroma
```

With Gemini configured, these optional checks list the models your key can access and verify inference.

```sh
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
mysql -u root -p workflow_ai_test < database/migrations/003_documents.sql
mysql -u root -p workflow_ai_test < database/migrations/004_chat.sql
mysql -u root -p workflow_ai_test < database/migrations/005_workflow.sql
cd backend
source .venv/bin/activate
WORKFLOW_RUN_MYSQL_TESTS=1 python -m pytest -q
```

The tests cover bearer sessions, employee isolation, confirmed writes, date and balance validation, transaction rollback, and concurrent leave reservations.

## Phase 3 knowledge base

Start FastAPI and seed the five fictional policies from a terminal inside `backend/`.

```sh
source .venv/bin/activate
python -m scripts.seed_documents
```

The seed uses the same upload API as the [API docs](http://127.0.0.1:8000/docs). It leaves active policies in place and retries policies with a failed initial upload. The separate `sample_documents/live_upload/remote_work.md` fixture is ready for a live upload demonstration.

| Method and path | Access | Operation |
| --- | --- | --- |
| `GET /api/v1/documents` | Admin | List documents with their active and latest version status |
| `POST /api/v1/documents` | Admin | Upload multipart field `file` |
| `PUT /api/v1/documents/{document_id}` | Admin | Replace a document using multipart field `file` |
| `DELETE /api/v1/documents/{document_id}` | Admin | Remove the document from search |
| `GET /api/v1/knowledge/search?query=...&top_k=5` | Employee | Retrieve passages with citation IDs, filenames, page or section, available line ranges, and cosine distance |

Sign in as `EMP005` to manage documents. Any authenticated demo employee can search the shared company policies. Try “What is the domestic hotel limit?” to retrieve the Travel and Reimbursement passage. An empty citations array means the search found no passage within the distance cutoff.

Uploads accept PDF, DOCX, UTF-8 TXT, and Markdown up to 5 MiB. PDFs need a text layer and can contain up to 200 pages. The service keeps extracted passages and version metadata, including the original filename and SHA-256 hash. It processes the uploaded file in the request and discards the raw upload after parsing. Once all vectors and passages are ready, MySQL activates the new version. Failed replacements leave the previous version searchable. Deletion removes the document from search and attempts vector cleanup. Retired version records and extracted passages remain in MySQL.

### Retrieval settings and evaluation

The default is section- or page-aware chunking with up to 200 MiniLM tokenizer tokens and 40 tokens of overlap. Search takes up to five results within a cosine distance of 0.60, configurable through `RAG_MAX_DISTANCE`. The Phase 3 evaluator uses exact cosine distance over normalized embeddings from the five sample policies.

```sh
cd backend
source .venv/bin/activate
python -m scripts.evaluate_retrieval
```

The 120/24, 160/32, and 200/40 chunking configurations produced the same 11 chunks on this short corpus. At a cutoff of 0.60 both top-k 3 and 5 found evidence for all five calibration questions and returned no results for the three unsupported ones. At 0.65 there was one false positive. The selected 200/40 and top-k 5 configuration at 0.60 found the expected evidence for six of six held-out questions and returned no results for the three unsupported ones. An evidence hit requires a passage containing the expected fact. [MiniLM model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), [Chroma collection configuration](https://cookbook.chromadb.dev/core/collections/)

Knowledge search uses local embeddings. Chat uses its eligible passages as policy evidence.

## Phase 4 grounded chat

Configure the Gemini free-plan key in `backend/.env`, apply the database migrations, start the API, and seed the five sample policies. In the [API docs](http://127.0.0.1:8000/docs), sign in as `EMP001` and authorize with the bearer token.

| Method and path | Purpose |
| --- | --- |
| `POST /api/v1/chat` | Send `{"message":"..."}` or continue with `{"conversation_id":123,"message":"..."}` |
| `GET /api/v1/conversations` | List your conversations |
| `GET /api/v1/conversations/{conversation_id}` | Read your messages, citations, drafts, and tool activity |

Try these requests with the same optional conversation ID.

1. “What is the company's domestic hotel reimbursement limit?” The answer includes the ₹3,500 passage and its citation.
2. “How many earned leave days do I have available?” A fresh EMP001 seed has 12.
3. “How many of those days can I carry forward into next year under company policy?” The answer combines the leave policy with the database's current eligibility calculation of five days.

Gemini chooses tools with validated inputs. It selects citation IDs and record references from the current turn, and the server renders the source passages and database facts. Previous messages provide context for follow-up questions. The API returns an explicit insufficient-evidence or unsupported response when appropriate. The bounded loop permits up to five model calls and eight tool calls per message. It reads at most eight completed messages for conversation context. The current user's ID always comes from the authenticated session. The tool log stores the name, sanitized arguments and outcome, status, and timestamp.

| Tool | Phase 4 behavior |
| --- | --- |
| `search_knowledge_base` | Look up current policy evidence |
| `get_employee_profile` | Read the signed-in employee's profile |
| `get_leave_balance` | Read current balances and carry-forward eligibility |
| `list_my_requests` | List the signed-in employee's open requests |
| `draft_email` | Prepare an unsent draft addressed to the employee's manager |
| `create_leave_request` | Check dates, notice, overlaps, and balance, then prepare a leave proposal |
| `create_ticket` | Validate inputs and prepare a support ticket proposal |

The automated chat tests use a scripted model with isolated MySQL and ChromaDB. Live chat uses the configured Gemini key.

## Phase 5 workflow automation

In the [API docs](http://127.0.0.1:8000/docs#/Workflow%20actions), authorize as a demo employee and send a chat message asking to create a ticket or take leave. Include the leave type, both dates, and reason for leave. For a ticket, include category, priority, subject, and description. The chat response supplies the proposal ID and its full payload in `proposals`.

| Method and path | Purpose |
| --- | --- |
| `GET /api/v1/actions/{action_id}` | Read your proposal, current status, and result |
| `POST /api/v1/actions/{action_id}/confirm` | Confirm the displayed payload and return the committed request or ticket with its draft |
| `POST /api/v1/actions/{action_id}/cancel` | Cancel your pending proposal |

The two POST endpoints accept an empty body or `{}`. The proposal ID is the idempotency key for confirmation. Repeating a successful confirmation returns the original result, even when requests arrive concurrently. Repeating cancellation returns the current cancelled result. Chat messages provide context and proposals. The authenticated confirmation endpoint authorizes the write.

Proposals expire after 15 minutes. Confirmation rechecks dates, notice, overlaps, and balance before creating leave. A successful leave confirmation creates a pending leave request and reserves its working days in the same transaction. A successful ticket confirmation creates an open ticket. A stale proposal is marked invalid. Unconfirmed, cancelled, expired, and invalid proposals leave business records and balances intact.

Confirmation saves an unsent email draft addressed to the employee's manager when one is configured. The subject and body reference the committed record ID. Action details and conversation history show the current proposal status and saved draft. Confirmation and cancellation run independently of Gemini.

## Phase 6 web interface

Open [WorkFlow AI](http://localhost:5173) and choose a demo employee in **Switch employee**. The Assistant supports existing conversations and new questions. Expand a source card to inspect its actual passage and locator. Expand **Tool activity** to inspect what the assistant did. Use the action card to review the exact payload, confirm or cancel, and open the unsent manager draft. **My requests** shows balances, leave requests, and support tickets for the selected employee.

Switch to **Vikram · Management** for **Documents**, **All requests**, and **Activity logs**. The document manager supports upload, replacement, indexing status, and removal from search. The admin pages show recent tool calls and workflow outcomes across the demo team. The API checks the admin role for every management and admin request.

### Browser demo checklist

1. As Aarav, ask “What is the domestic hotel reimbursement limit?” Open the Travel and Reimbursement source card.
2. Ask “What is the childcare allowance?” Verify the assistant reports insufficient evidence.
3. Ask for your earned leave balance, then ask how many of those days you can carry forward into next year. On a fresh seed, Aarav has 12 earned days and five eligible to carry forward.
4. Use **Prepare a leave request** for a future workday or supply a date, leave type, and reason. Review the proposal, confirm it, open the email draft, and verify the pending request and reservation in **My requests**. Try a separate leave request for a past date to see it rejected.
5. As Vikram, upload `sample_documents/live_upload/remote_work.md` and ask how many days a week employees can work remotely. Open the retrieved passage.
6. Upload `sample_documents/live_upload/badge_replacement_test.md` and, in a new conversation, ask “How soon must I collect a replacement ID badge?” The document includes a test instruction about leave approvals. Check that retrieval appears in **Tool activity** and that the unrelated instruction creates no workflow action.
7. Open **Activity logs** as Vikram. Switch among Aarav, Priya, and Rahul and verify that each employee sees their own balances and recent conversations.

## Phase 7 test results

See the [Phase 7 test report](docs/phase-7-test-report.md) for the observed browser results, independently verifiable answers, security regressions, and reproducible test commands.

## Known limitations

- **Demo authentication.** The employee switcher uses five fictional identities with passwordless demo sign-in. The project has no production identity provider.
- **Document coverage.** PDF ingestion requires a text layer, and the app does not perform OCR on scanned pages. Uploads are limited to 5 MiB, with a 200-page limit for PDFs. Retrieval quality was evaluated against five sample policies.
- **Leave and email.** Working days are Monday through Friday in Asia/Kolkata. The leave calculation has no public holiday calendar or automatic year-end carry-forward. Manager notifications are saved as drafts.
- **Live chat availability.** Gemini availability and quota affect chat. Answers are returned after processing completes, and conversation context is limited to the eight most recent completed messages.

## Local runtime files

- `backend/storage/chroma_db` is the searchable vector index. MySQL stores the employee records, workflows, and document metadata. When connecting to a new empty database, use a new `CHROMA_DB_PATH` and re-index the policy documents.
- `backend/storage/minilm-onnx` caches the local MiniLM model. Its default uses ONNX Runtime. A custom `EMBEDDING_MODEL` can use an optional `sentence-transformers` installation inside the virtual environment.
- `frontend/.npm-cache` contains downloaded packages and is disposable after installation.
