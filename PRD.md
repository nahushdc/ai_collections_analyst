# Product Requirements Document
## AI Collections Analyst

**Version:** 1.0
**Date:** March 2026
**Status:** Draft

---

## 1. Overview

### 1.1 Purpose
AI Collections Analyst is an internal analytics tool that enables collections teams at lending organisations to query their loan portfolio data using plain English. It replaces ad-hoc spreadsheet work and dependency on data analysts for routine reporting, giving collections managers and agents self-serve access to portfolio insights in seconds.

### 1.2 Problem Statement
Collections teams deal with large, time-sensitive datasets — tens of thousands of loans segmented by DPD bucket, geography, agent, POS band, and communication channel. Today, extracting insight from this data requires either:

- Writing pandas / SQL queries (requires technical skill the typical collections manager does not have), or
- Waiting for a data analyst to produce a report (introduces a 1–2 day lag and creates bottlenecks).

This means collections managers make decisions with stale data, miss intra-day trends, and cannot quickly validate hypotheses ("Is the 90+ bucket performing better this month in the South?").

### 1.3 Solution
A chat-driven analytics interface backed by an LLM that translates natural-language questions into executable pandas code, runs the code against the live portfolio dataset, and returns visualised results — tables, bar charts, line charts, or pie charts — instantly.

---

## 2. Goals and Non-Goals

### 2.1 Goals
- Allow any collections team member to self-serve data questions without SQL or Python knowledge.
- Reduce time-to-insight from hours/days to under 30 seconds.
- Display pre-computed portfolio KPIs (AUM, collection rate, regional breakdown, DPD buckets) without requiring a query.
- Support the full analytical workflow: ask → preview logic → refine → confirm → visualise → export.
- Work against monthly CSV data dumps that are loaded at startup.

### 2.2 Non-Goals
- Real-time data ingestion or live database connectivity (data is batch-loaded at startup).
- Agent-level call recording or dialer integration.
- Predictive modelling or ML-based risk scoring.
- Multi-tenant / multi-organisation support in this version.
- Self-service onboarding for non-technical teams to upload their own data.

---

## 3. Users

### Primary Users
| Persona | Description | Key Need |
|---|---|---|
| **Collections Manager** | Owns a region or DPD bucket. Reviews daily performance and prioritises agent focus areas. | Fast answers to "how is X performing vs target?" without waiting for a report. |
| **Portfolio Analyst** | Produces the weekly/monthly performance decks. | Quick ad-hoc analysis and export to Excel to drop into presentations. |

### Secondary Users
| Persona | Description | Key Need |
|---|---|---|
| **Senior Leadership** | Wants high-level portfolio health metrics. | Dashboard overview that loads instantly, no query required. |
| **Collections Agent** | Individual contributor working a contact list. | Lookup of their own performance metrics (if agent-level access is added). |

---

## 4. User Stories

### 4.1 Dashboard
- As a Collections Manager, I want to see total AUM, MTD collection, collection rate, active states, average attempts, and average connects on a single screen so I can assess portfolio health without asking a question.
- As a Collections Manager, I want a regional breakdown (North / South / East / West) with case counts and conversion rates so I can identify which region needs attention today.
- As a Collections Manager, I want a DPD bucket distribution so I can see how much of the portfolio is in early, mid, and late delinquency.

### 4.2 Natural Language Query
- As a Collections Manager, I want to type "Show me top 10 agents by conversion rate in the North" and get a ranked table back so I can quickly identify high performers to replicate their approach.
- As a Portfolio Analyst, I want the system to tell me what it understood before it runs the query so I can correct its interpretation if it got something wrong.
- As a Portfolio Analyst, I want to refine a query ("now filter only the 60-90 DPD bucket") without starting over so I can iterate quickly.
- As a Portfolio Analyst, I want to export any query result to Excel so I can include it in a report.
- As any user, I want recent queries to persist in a sidebar so I can re-run or revisit previous analyses.

### 4.3 Edge Cases
- As any user, when I ask a question outside the scope of the data (e.g. "What is the weather today?"), I want a clear message telling me the system cannot answer it rather than a confusing error.
- As any user, when the LLM generates code that errors, I want a readable error message rather than a raw Python traceback.

---

## 5. Functional Requirements

### 5.1 Dashboard (pre-computed metrics)

| ID | Requirement |
|---|---|
| F-101 | On load, display a Portfolio Overview card row: Total AUM, MTD Collection, Collection Rate (%), Total Cases, Active States, Avg Attempts, Avg Connects, and Date Range. |
| F-102 | Display a Regional Breakdown table/chart with: Region name, case count, case %, conversion rate. Sorted by case % descending. |
| F-103 | Display a DPD Bucket Breakdown with bucket name (Pre-due / 0-30 / 30-60 / 60-90 / 90+), case count, case %, AUM, and collection. Buckets appear in DPD order, not alphabetical. |
| F-104 | Dashboard metrics must load asynchronously; show skeleton loaders until data is ready. |

### 5.2 Natural Language Query — Two-Step Flow

| ID | Requirement |
|---|---|
| F-201 | A user types a question in a chat input. The system returns a **Preview** response: a plain-English summary of the query logic it intends to run (grouping column, output columns with their derivation logic, filters applied, sort order). No data is returned at this step. |
| F-202 | The user can **Confirm** the previewed logic to execute it, or **Modify** it by describing a change in natural language. |
| F-203 | On confirm, the system generates and executes pandas code against the loaded DataFrame and returns: column list, row data (JSON), row count, chart specification, and equivalent SQL. |
| F-204 | The system automatically selects an appropriate chart type: `single_value` (1 row, ≤2 numeric cols), `pie` (2–6 rows, 1 numeric col), `line` (temporal x-axis), `horizontal_bar` (>20 rows), `bar` (default multi-row). Falls back to `table_only` when no numeric columns are present. |
| F-205 | The system handles a **Grand Total** row appended to results — it must be excluded from chart rendering but shown at the bottom of the table. |
| F-206 | If the LLM determines the question cannot be answered from the available data, it returns a `CANNOT_ANSWER` response with a human-readable explanation — no code is executed. |
| F-207 | The equivalent SQL for any query is displayed alongside the result so technically literate users can verify or reuse it. |

### 5.3 Chat Interface

| ID | Requirement |
|---|---|
| F-301 | Chat history (questions + results) persists in `localStorage` across browser sessions. |
| F-302 | A sidebar lists the 20 most recent queries with timestamps; clicking one re-displays that result. |
| F-303 | Users can search past queries by keyword in the sidebar. |
| F-304 | Users can favourite a query for quick access. |
| F-305 | Quick-access buttons surface 4–6 suggested queries to help new users get started. |
| F-306 | A loading state is shown during query execution, with context-specific messages derived from detected query intent (e.g. "Ranking agents…" for a top-performers query). |

### 5.4 Data & Derived Columns

| ID | Requirement |
|---|---|
| F-401 | The system must normalise raw CSV column names from multiple source naming conventions into a standard schema at load time (e.g. `Resolution amount` → `Collected Amount`, `Principal Balance Amount` → `POS`). |
| F-402 | Derived columns computed at load time: Conversion Rate (Collected ÷ POS × 100), POS Band (`<5K` / `5K-10K` / `10K-20K` / `>20K`), DPD Bucket (`Pre-due` / `0-30` / `30-60` / `60-90` / `90+`), MOB Bucket, Region (from State), Resolved flag, per-channel Attempt / Contact / PTP flags, and Overall roll-ups. |
| F-403 | When a channel count column is absent but a delivery percentage column is present, the count must be derived (sent × delivery % / 100). |
| F-404 | Unknown states must map to `Other` region rather than cause an error. |

### 5.5 Export

| ID | Requirement |
|---|---|
| F-501 | Any query result can be exported to `.xlsx` via a single button click. |
| F-502 | The exported file includes column headers and all data rows, with number formatting applied. |

---

## 6. Non-Functional Requirements

| Category | Requirement |
|---|---|
| **Performance** | Dashboard KPIs must render within 2 seconds on a warm server with ≤100k rows. Query responses (including LLM round-trip) must complete within 15 seconds at p95. |
| **Reliability** | LLM or execution errors must never surface raw Python tracebacks to the user. All error states must be caught and presented as readable messages. |
| **Security** | LLM-generated code runs inside a controlled `exec()` namespace; the namespace must not expose filesystem, network, or `os` module access. The OpenAI API key must be loaded from environment variables only — never committed or returned via any API response. |
| **Usability** | The interface must work on 1280px+ screens. Dark and light themes must be supported, with the preference persisted to `localStorage`. |
| **Data Privacy** | The product operates on internal loan data. No customer PII should be logged server-side beyond what is required for error diagnosis. Query text sent to the LLM should not contain raw row-level PII — only aggregated results are passed back. |
| **Deployability** | Must deploy as a single Python web service (FastAPI + Uvicorn) served via Render.com. The frontend is compiled to static assets and served by the same process or a CDN. |

---

## 7. Data Model

### 7.1 Standard Column Schema (post-normalisation)

| Column | Type | Description |
|---|---|---|
| Loan Number | string | Unique loan identifier |
| State | string | Borrower state |
| Region | string | North / South / East / West (derived from State) |
| DPD | int | Days past due |
| DPD Bucket | category | Pre-due / 0-30 / 30-60 / 60-90 / 90+ |
| POS | float | Principal outstanding |
| POS Band | category | <5K / 5K-10K / 10K-20K / >20K |
| Collected Amount | float | Amount collected in the current cycle |
| Conversion Rate | float | Collected ÷ POS × 100 |
| Month on Book | int | Loan age in months |
| MOB Bucket | category | <1.5Years / 1.5-2Years / 2-5Years / >5Years |
| Agent Name | string | Assigned collections agent |
| Status | string | COLLECTED / PENDING / etc. |
| Resolved | int | 1 if Status = COLLECTED, else 0 |
| IVR Sent count | float | IVR messages sent |
| IVR Delivered count | float | IVR messages delivered |
| IVR PTP | int | 1 if IVR response = "Promise to pay" |
| WhatsApp Sent count | float | WhatsApp messages sent |
| WhatsApp PTP | int | 1 if WhatsApp response = "Promise to pay" |
| Call Sent count | float | Outbound calls attempted |
| Call Delivered count | float | Calls connected |
| Call PTP | int | 1 if call disposition indicates PTP |
| Call PTP Conversion | int | 1 if PTP + Status = COLLECTED |
| Tara Call Sent count | float | Tara AI calls attempted |
| Tara Call PTP | int | 1 if Tara response = PTP |
| Overall Attempted | int | 1 if attempted via any channel |
| Overall Contactable | int | 1 if contacted via any channel |
| Overall PTP | int | 1 if PTP via any channel |

### 7.2 Supported Input Formats
- CSV (`.csv`) and gzip-compressed CSV (`.csv.gz`)
- Excel (`.xlsx`, `.xls`) — planned

---

## 8. System Architecture

```
┌──────────────────────────────────────────────────────┐
│                   Browser (React + Vite)              │
│  CollectionsDashboard → api/client.js → FastAPI       │
└────────────────────────┬─────────────────────────────┘
                         │ HTTP
┌────────────────────────▼─────────────────────────────┐
│                FastAPI Application                    │
│                                                       │
│  /api/metrics   /api/regions   /api/buckets           │
│  /api/query     /api/query/preview                    │
│  /api/query/confirm  /api/query/modify-logic          │
│  /api/export                                          │
│                                                       │
│  ┌─────────────┐  ┌──────────────┐  ┌─────────────┐ │
│  │ data/loader │  │  llm/client  │  │query/executor│ │
│  │ (ETL + cache│  │ (OpenAI API) │  │(exec sandbox)│ │
│  └──────┬──────┘  └──────┬───────┘  └──────┬──────┘ │
└─────────┼────────────────┼─────────────────┼─────────┘
          │                │                 │
   CSV/GZ file        OpenAI API        In-process
   (startup load)     (GPT-4.1-mini)    pandas exec
```

### Two-Step Query Flow
```
User types question
        │
        ▼
POST /api/query/preview
  └─ LLM call 1 (parse_query)
  └─ Returns: grouping col, output columns, filters, sort
        │
  User reviews / modifies
        │
        ▼
POST /api/query/confirm
  └─ LLM call 2 (generate_code)
  └─ exec() pandas code in sandbox
  └─ detect_chart_type()
  └─ Returns: rows, columns, chart spec, SQL
```

---

## 9. Key Metrics (Product Success Criteria)

| Metric | Target |
|---|---|
| Time-to-insight (question → result) | < 15 seconds at p95 |
| Query success rate (no LLM/execution error) | > 90% of submitted queries |
| CANNOT_ANSWER rate (out-of-scope questions) | < 5% of submitted queries |
| Dashboard load time | < 2 seconds |
| Weekly active users (post-launch) | ≥ 80% of collections management team |

---

## 10. Risks and Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| LLM generates incorrect pandas code (wrong column names, wrong aggregation) | Medium | High | Two-step preview flow lets users validate logic before execution; generated SQL shown for verification |
| Column names in monthly data dump change without notice | Medium | High | Column mapping layer normalises known aliases; unknown columns are surfaced as warnings at load time |
| LLM hallucinates a column that does not exist | Medium | Medium | Execution errors are caught and returned as readable messages; column list injected into every prompt |
| Sensitive loan data sent to OpenAI | Low | High | Only column names, schema metadata, and aggregated results are sent — no individual loan rows |
| Large dataset (>500k rows) causes slow load or OOM | Low | Medium | DataFrame cached at startup; consider chunked loading or database backend for scale |
| Prompt injection via user query | Low | Medium | User input is wrapped in a structured prompt; generated code runs in a restricted namespace |

---

## 11. Open Questions

1. **Data refresh cadence** — Should the data reload automatically (e.g. nightly SFTP drop) or continue requiring a manual server restart? If automated, what is the file naming / versioning convention?
2. **Multi-month analysis** — Users currently only see one month's data (Jan-2026). Should the product support loading and querying across multiple monthly files for trend analysis?
3. **Access control** — Should different users (e.g. regional managers vs. senior leadership) see different subsets of the data, or is the current single-tenant model sufficient?
4. **Agent-level access** — Should individual collections agents be able to log in and see only their own accounts?
5. **Audit log** — Should all queries (question text + generated code) be logged for compliance or debugging purposes?
6. **LLM provider flexibility** — Is there a requirement to support models other than OpenAI (e.g. Azure OpenAI, on-premises LLM) for data residency reasons?
