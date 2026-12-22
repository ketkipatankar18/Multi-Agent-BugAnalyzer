# <img src="frontend/public/logo.png" alt="BugAnalyzer logo" width="36" height="36" align="absmiddle"> BugAnalyzer — Multi-Agent System for Automated Bug Resolution

A 5-agent LangGraph pipeline that analyzes software bugs against 100k resolved Apache JIRA tickets and returns a structured root cause analysis, a fix recommendation, and an independently assessed priority — with human-in-the-loop escalation for security and low-confidence cases.

---

## Demo

<a href="assets/buganalyzer.gif">
  <img src="assets/buganalyzer.gif" alt="BugAnalyzer demo" width="100%">
</a>

*A bug is analyzed live by five agents, a severe one is escalated to Slack and Jira, and a reviewer rejects the draft with a note and approves the rewrite.*

> **Live demo:** https://buganalyzer.vercel.app/
>
> Try the built-in examples on the home page, or paste your own bug. Each analysis streams live as the five agents finish.

---

## Architecture

![BugAnalyzer architecture](assets/Block_Diagram.png)

<details>
<summary>Text version of the diagram</summary>

```
User submits bug report (title + description + stack trace + priority)
    ↓
┌─────────────────────────────────────────┐
│  Agent 1: Classifier (Gemini Flash)     │
│                                         │  ← runs in parallel
│  Agent 2: Severity   (Gemini Flash)     │
│           (urgency, SLA risk, production│
│            impact, recommended priority)│
└─────────────────────────────────────────┘
    ↓
Agent 3: Retriever
    ├── nomic-embed-text-v1.5 encodes query
    ├── Weaviate fetches top 50 candidates
    └── Cohere Rerank trims to top 15
    ↓
Agent 4: Draft Response (Claude Sonnet, streamed token by token)
    ├── MCP tool: get_ticket_details (on demand, PostgreSQL)
    ├── MCP tool: search_full_dataset (on demand, PostgreSQL full-text search)
    └── Generates the analysis + confidence score
    ↓
Agent 5: Escalation (Rules + Groq Qwen)
    ├── Rule triggers: security, low confidence, no match
    ├── Groq sentiment check for borderline cases
    ├── MCP tool: notify_reviewer → Slack
    └── MCP tool: create_jira_ticket → Atlassian
    ↓
Response to user  OR  Human review queue
```

</details>

---

## Features

- **5-agent LangGraph pipeline** — Classifier and Severity run in parallel via ThreadPoolExecutor
- **Weaviate + Cohere Rerank retrieval** — 50 semantic candidates reranked to the top 15 using Cohere's cross-encoder
- **nomic-embed-text-v1.5 embeddings** — 8192-token context avoids the 22% truncation seen with 512-token models across the dataset
- **Claude Sonnet with MCP tool access** — an agentic loop lets Claude fetch a specific ticket's discussion or keyword-search the full ticket set before writing the analysis
- **Independent priority assessment** — priority is judged from the bug itself, not from similar tickets, and shown next to the priority the reporter set
- **Confidence-calibrated escalation** — low confidence, security keywords, and urgent sentiment all trigger escalation
- **Groq (Qwen) sentiment check** — borderline cases (0.5–0.65 confidence) go through a fast sentiment classifier
- **Slack notifications** — escalation alerts sent to the reviewer channel with a link to the review queue
- **Atlassian Jira integration** — escalated bugs create real tickets using the assessed priority, with the reasoning at the top of the description
- **Human-in-the-loop review queue** — admins approve or reject the AI analysis with a reviewer note, which the submitter sees on their results page; a rejection with a note triggers a rewrite (up to two revisions)
- **Live pipeline view** — progress and the draft response stream to the browser over Server-Sent Events; a page refresh reconnects and replays the stream
- **Follow-up chat** — multi-turn conversation grounded in the original analysis, stored server-side so it survives a reload
- **Answer feedback with retry** — 👍/👎 on each follow-up answer; a 👎 with a reason triggers one second attempt
- **Structured audit logging** — every analysis logged to JSONL with confidence, similarity, tool calls, response time, and escalation outcome
- **Circuit breakers** — Slack and Jira outages degrade gracefully, and the analysis always completes
- **TTL cache** — repeated ticket lookups are served from memory
- **Auth & roles** — JWT cookie login with admin and viewer roles; the Review Queue link is shown to admins only
- **Rate limiting and capacity limits** — per-endpoint limits, a cap on concurrent pipelines, and a configurable daily analysis cap to protect a public demo
- **PostgreSQL persistence** — analyses, chat history, review decisions, and the searchable ticket table

---

## Reliability

- **Concurrency control:** a lock around the shared embedding model, so simultaneous analyses don't collide
- **Idempotent reviews:** the first decision on a review item wins and a second one is rejected, so Jira gets one update
- **Duplicate protection:** the same visitor submitting the same bug reuses the existing run instead of starting another
- **Result caching:** identical bug reports are served from a 24-hour Redis cache with no LLM calls
- **Stale-run detection:** a run killed by a restart is detected and reported instead of hanging
- **Bounded retries:** timeouts, exponential backoff with jitter and an attempt limit for AI and API calls

---

## Escalation Logic

| Trigger | Condition | Action |
|---|---|---|
| Low confidence | score < 0.5 | Escalate + Slack + Jira |
| Security issue | category == "security" | Escalate + Slack + Jira |
| Security keywords | injection, xss, rce, etc. in description | Escalate + Slack + Jira |
| Immediate severity | Gemini flags escalate_immediately | Escalate + Slack + Jira |
| No similar issues | 0 tickets retrieved | Escalate + Slack + Jira |
| Urgent sentiment | Groq detects distress (0.5–0.65 confidence) | Escalate + Slack + Jira |

The Jira ticket's priority is the **assessed** priority from the Severity agent (mapped to the Jira scheme Highest / High / Medium / Low / Lowest). If no assessment is available, it falls back to the priority the reporter chose.

---

## Repository Structure

```
Multi_Agent_BugAnalyzer/
├── services/
│   ├── app.py                   # FastAPI backend — all endpoints
│   ├── graph.py                 # LangGraph graph definition
│   ├── agents.py                # All 5 agents
│   ├── auth.py                  # JWT auth, login, session management
│   ├── db.py                    # PostgreSQL — analyses, chat, reviews
│   ├── jobs.py                  # Redis job queue + SSE streaming
│   ├── mcp_tools.py             # MCP tools: Slack, Jira, ticket lookup + search, circuit breakers
│   ├── resilience.py            # Retry policy: exponential backoff with jitter, attempt limit
│   ├── audit_log.py             # Structured JSONL audit logging
│   ├── logger.py                # Logging config
│   ├── seed_admin.py            # Creates default admin user on first run
│   ├── create_user.py           # CLI utility to create users
│   └── load_tickets_postgres.py # One-time, resumable load of the ticket CSV into PostgreSQL
│
├── frontend/
│   ├── app/
│   │   ├── page.tsx            # Home — bug input form, examples, Clear button
│   │   ├── results/page.tsx    # Results — live pipeline, sections, priority, chat
│   │   ├── review/page.tsx     # Human review queue (admin)
│   │   ├── login/page.tsx      # Admin login
│   │   └── components/
│   │       └── NavBar.tsx      # Shared header: Search, and Review queue for admins
│   ├── lib/
│   │   └── api.ts              # Auth-aware fetch wrapper
│   └── public/
│       └── logo.png            # Project logo (header + README)
│
├── scripts/
│   ├── create_dataset.py                  # 1.1M → 714k cleaned → train/eval/demo split
│   └── create_embeddings_weaviate.ipynb   # Kaggle T4 GPU embedding pipeline
│
├── assets/
│   ├── Block_Diagram.png       # Architecture diagram used in this README
│   └── buganalyzer.gif         # Demo walkthrough used in this README
│
├── requirements.txt
├── .env.example                # Environment variable template
├── .gitignore
└── README.md
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js, React, TypeScript, Tailwind CSS |
| Backend | FastAPI, Python |
| Orchestration | LangGraph, ThreadPoolExecutor (parallel agents) |
| Vector Store | Weaviate Cloud |
| Embedding Model | nomic-embed-text-v1.5 (8192-token context, 768 dims) |
| Reranking | Cohere Rerank v3 (rerank-english-v3.0) |
| Agent LLMs | Gemini Flash (Classifier + Severity), Claude Sonnet (Draft Response + chat), Groq Qwen (Escalation) |
| MCP Tools | Anthropic tool_use API — get_ticket_details, search_full_dataset, notify_reviewer, create_jira_ticket |
| Streaming | Server-Sent Events (SSE) via Redis job queue |
| Auth | JWT, bcrypt, role-based access control |
| Database | PostgreSQL (analyses, chat, reviews, ticket full-text search), Redis (job queue + SSE) |
| Notifications | Slack Incoming Webhooks |
| Issue Tracking | Atlassian Jira REST API v2 |
| Resilience | Circuit breakers, bounded retries with backoff and jitter, Redis result cache, TTL cache |
| Audit Logging | JSONL append-only structured logs |
| Hosting | Railway (API, PostgreSQL, Redis), Vercel (frontend) |

---

## How It Works

### 1. Classification and Severity (Parallel)

Two Gemini Flash agents run concurrently. The Classifier assigns category, component, and root cause family, and builds an enriched search query for Weaviate. The Severity agent independently assesses urgency, SLA risk, and production impact, recommends a priority, and flags whether to escalate immediately.

### 2. Retrieval

The enriched query (plus up to 300 chars of stack trace) is embedded using `nomic-embed-text-v1.5` with a `search_query:` prefix. Weaviate returns 50 candidates by cosine similarity. Cohere's cross-encoder reranks them to the top 15 using the original bug description as the query — a two-stage approach that catches cases where semantic similarity alone surfaces loosely related tickets.

### 3. Draft Response with MCP Tools

Claude Sonnet receives the top 15 tickets and the full bug context. Before writing the analysis, Claude can call two MCP tools: `get_ticket_details` to read the discussion of a specific ticket, or `search_full_dataset` to keyword-search all 100k tickets when the retrieved ones don't match well. Both query PostgreSQL (exact lookup by key, and ranked full-text search). Claude then writes the analysis, streamed to the browser as it is generated, and assigns a confidence score. Ticket keys in the answer are only linked if they appear in the evidence list.

### 4. Escalation

Rule-based checks run first — no LLM needed for clear cases. For borderline confidence scores (0.5–0.65), a Groq-hosted Qwen model performs a single-word urgency classification. When escalation fires, `notify_reviewer` posts a structured Slack message with severity, reasons, and a link to the review queue. `create_jira_ticket` creates a real ticket in the configured Atlassian project, with the assessed priority and its reasoning at the top of the description.

### 5. Human Review

Escalated bugs appear in the `/review` queue for admins. Reviewers read the AI draft, add a note, and approve or reject. A rejection with a note triggers a rewrite from that feedback, up to two revisions. The decision and note are stored and shown on the submitter's results page.

---

## Data Pipeline

Raw dataset: [tedlozzo/apaches-jira-issues](https://www.kaggle.com/datasets/tedlozzo/apaches-jira-issues) — 1.1M Apache JIRA issues across Kafka, Hadoop, Spark, Cassandra, and 100+ other projects.

**Processing steps:**
1. `scripts/create_dataset.py` — joins issues + comments, filters to resolved tickets, produces `jira_rag.csv` (714k rows)
2. Stratified split → `jira_train.csv` (95%) + `jira_eval.csv` (5% holdout) + `jira_demo.csv` (100k stratified sample for the Weaviate free tier)
3. `scripts/create_embeddings_weaviate.ipynb` — runs on a Kaggle T4 GPU, embeds `jira_demo.csv` into Weaviate with the `search_document:` prefix
4. `services/load_tickets_postgres.py` — loads the same 100k tickets into PostgreSQL (primary key on the ticket key, plus a full-text search index) for the ticket lookup and search tools

**Why nomic-embed-text-v1.5 over BGE-base:**
Token distribution analysis on 714k tickets showed 22% truncation at the 512-token limit. nomic-embed-text-v1.5's 8192-token context reduces truncation to 0% across the full dataset.

---

## Local Setup

### Prerequisites
- Python 3.11+
- Node.js 18+
- PostgreSQL
- Redis
- Weaviate Cloud account (free sandbox)
- API keys for Anthropic, Google (Gemini), Cohere, Groq

### 1. Clone and install

```bash
git clone https://github.com/ketkipatankar18/Multi-Agent-BugAnalyzer.git
cd Multi-Agent-BugAnalyzer
pip install -r requirements.txt
cd frontend && npm install
```

### 2. Configure environment

```bash
cp .env.example .env
# Fill in your values — see .env.example for all required keys
```

Never commit `.env`.

### 3. Set up PostgreSQL and Redis

```bash
# PostgreSQL — create database and user
createdb buganalyzer

# Redis — start the server
redis-server
```

### 4. Load the ticket data (one time)

The ticket lookup tools read from PostgreSQL. Place `jira_demo.csv` next to the repository (or set `JIRA_CSV_PATH`) and run:

```bash
cd services
python load_tickets_postgres.py            # fresh load
python load_tickets_postgres.py --resume   # continue after an interrupted load
```

### 5. Start the backend

```bash
cd services
python seed_admin.py    # first run only — creates default admin user
uvicorn app:app --host 0.0.0.0 --port 8000 --reload
```

Startup loads the embedding model and connects to Weaviate. The first run can take a minute or more while the model loads.

Default admin credentials are set via `ADMIN_USERNAME` and `ADMIN_PASSWORD` in your `.env`.

### 6. Start the frontend

```bash
cd frontend
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

---

## Deployment

The live demo runs the API on **Railway** (with its PostgreSQL and Redis services) and the frontend on **Vercel**.

- Point the API's `DATABASE_URL` and `REDIS_URL` at the Railway services using **variable references**, not pasted values, so credentials stay in Railway.
- Load the ticket table once, over Railway's private tunnel (`railway connect <postgres-service> --tunnel-only`), by running `load_tickets_postgres.py` against the URL it prints.
- Set the secrets (API keys, Slack webhook, Jira token, JWT secret, admin password) as service variables only, never in the repository.

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/analyze` | Start the 5-agent pipeline; returns a job id (rate limited) |
| GET | `/jobs/{job_id}/stream` | SSE stream: live pipeline progress, draft tokens, and the final result |
| GET | `/analyses/{analysis_id}` | A stored analysis, including its review status and reviewer note |
| GET | `/analyses` | List analyses (admin only) |
| POST | `/chat/{analysis_id}` | Follow-up question, or a retry of the latest answer after a 👎 |
| GET | `/chat/{analysis_id}` | Stored follow-up conversation |
| POST | `/chat/{analysis_id}/vote` | 👍/👎 on a follow-up answer |
| POST | `/feedback` | 👍/👎 on the analysis |
| GET | `/feedback/summary` | Feedback stats (admin only) |
| GET | `/review-queue` | Human review queue (admin only) |
| PATCH | `/review-queue/{item_id}` | Approve or reject a review item (admin only) |
| GET | `/admin/users` | List users (admin only) |
| POST | `/admin/users` | Create a user (admin only) |
| PATCH | `/admin/users/{username}/active` | Enable or disable a user (admin only) |
| GET | `/admin/audit-log` | Recent audit log entries (admin only) |
| POST | `/auth/login` | Login — sets the session cookie |
| POST | `/auth/logout` | Logout — clears the session |
| GET | `/auth/me` | Current user and role |
| GET | `/health` | Health check |

Rate limits (per client, configurable by environment variable): analyze 3/min, chat 10/min, login 5/min. A daily cap on analyses (default 300) protects the public demo.

---

## Key Design Decisions

**Why 5 agents instead of one LLM call?**
Each agent has a distinct job and the best model for that job. Gemini Flash is fast and cheap for classification. Cohere is purpose-built for reranking. Claude Sonnet produces the highest-quality structured analysis. Groq's Qwen model gives fast sentiment classification. One LLM call can't specialize.

**Why nomic-embed-text-v1.5 over all-MiniLM or BGE-base?**
Token distribution analysis on the actual dataset showed 22% of tickets exceed 512 tokens. BGE-base and MiniLM silently truncate those tickets during indexing, degrading retrieval quality. nomic's 8192-token context handles the full dataset at 0% truncation.

**Why two-stage retrieval (Weaviate → Cohere Rerank)?**
Weaviate's approximate nearest neighbour search is fast, but its similarity score measures embedding distance, not relevance to the specific bug. Cohere's cross-encoder reads the bug description and each ticket together and scores actual relevance, surfacing better results at the top 15.

**Why MCP tools instead of hardcoded tool calls?**
MCP lets Claude decide when it needs more information rather than always fetching it. When the retrieved tickets are directly relevant, Claude can write immediately. When they are loosely matched, Claude can search the full ticket set for better ones. The agent drives the decision.

**Why are tickets in PostgreSQL rather than a CSV or SQLite file?**
The ticket data is about 200 MB, too large to ship through git, and a container's local disk doesn't persist between deploys. Putting it in PostgreSQL gives exact lookup by key and ranked full-text search (a generated `tsvector` column with a GIN index), and the tools work the same locally and in production.

**Why is the priority assessed separately from retrieval?**
Similar tickets show how bugs were *fixed*, not how urgent *this* bug is. The Severity agent judges priority from the bug itself, and the results page shows it beside the reporter's choice. That assessed value is what Jira receives.

**Why SSE instead of polling?**
Server-Sent Events push each pipeline stage to the frontend as it completes, with no polling overhead. Redis stores events by job id, so a page refresh reconnects and replays the full stream from the beginning — no progress is lost.

**Why circuit breakers for Slack and Jira?**
External API failures should never crash the analysis. A Slack outage means the reviewer doesn't get a notification — it doesn't mean the user should get a 500 error. Circuit breakers absorb the failure, log it, and let the pipeline complete. Only server errors, timeouts and rate limits count toward opening a breaker; a rejected request (a 4xx) does not.

---

## Dataset

[Apache JIRA Issues](https://www.kaggle.com/datasets/tedlozzo/apaches-jira-issues) — 1.1M issues from Apache projects including Kafka, Hadoop, Spark, Cassandra, Hive, and 100+ others.

A 100k stratified sample is embedded using `nomic-embed-text-v1.5` and stored in Weaviate Cloud (collection: `JiraIssues`, dims=768, metric=cosine), and the same 100k tickets are stored in PostgreSQL for lookup and search.