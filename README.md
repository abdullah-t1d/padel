# Padel Desk — Padel Court Booking and Payment System

[![CI](https://github.com/abdullah-t1d/padel/actions/workflows/ci.yml/badge.svg)](https://github.com/abdullah-t1d/padel/actions/workflows/ci.yml)

Padel Desk is a web application for a padel club's front desk.

- **Bookings:** staff check court availability, create, edit, search and cancel
  bookings.
- **Payments:** staff record **simulated** payments. Refunds are issued
  automatically when a paid booking is cancelled.
- **Reporting:** live statistics are calculated straight from the database.

The project was built for the course **CCSW 415 — Software Quality and
Metrics** at the University of Jeddah. Its code is measured with six software
measurement techniques taught in the course.

| | |
|---|---|
| **Course** | CCSW 415 Software Quality and Metrics, University of Jeddah |
| **Instructor** | Dr. Mohammed Taher |
| **Team** | Abdullah Alahmadi · Osama Alghamdi |
| **Stack** | Python 3.12 standard library (`http.server`, `sqlite3`), HTML, CSS, a little JavaScript |
| **Live demo** | <https://padel-desk-production.up.railway.app> (hosted on Railway; fictional data, simulated payments) |

> **Demonstration system.** All payments are simulated and all customer data is
> fictional. The application never asks for, stores or transmits card
> numbers, and it is not connected to any payment gateway.

---

## Contents

- [Screenshots](#screenshots)
- [Features](#features)
- [Architecture](#architecture)
- [Running locally](#running-locally)
- [Configuration](#configuration)
- [Deploying to Railway](#deploying-to-railway)
- [Testing](#testing)
- [Software quality measurement](#software-quality-measurement)
- [Measurement results](#measurement-results)
- [Repository layout](#repository-layout)
- [Limitations](#limitations)

## Screenshots

All screenshots were captured with Playwright from a freshly seeded demo
database:

- **Desktop:** 1440 px wide at 2× scale.
- **Mobile:** 390 px wide at 3× scale.

To capture them again, run `python scripts/capture_screenshots.py`.

| Dashboard | Available courts |
|---|---|
| ![Dashboard](docs/screenshots/01-dashboard.png) | ![Available courts](docs/screenshots/02-available-courts.png) |
| **New booking** | **Manage bookings** |
| ![New booking](docs/screenshots/03-new-booking.png) | ![Manage bookings](docs/screenshots/04-manage-bookings.png) |
| **Payments and transactions** | **Reports and analytics** |
| ![Payments](docs/screenshots/06-payments.png) | ![Reports](docs/screenshots/07-reports.png) |
| **Software quality metrics** | **Booking detail** |
| ![Quality metrics](docs/screenshots/08-quality-metrics.png) | ![Booking detail](docs/screenshots/05-booking-detail.png) |
| **Server-side validation** | **Overlap rejected** |
| ![Validation](docs/screenshots/09-validation-errors.png) | ![Overlap](docs/screenshots/10-overlap-rejected.png) |

### Booking life cycle: before and after

These screenshots follow one booking through creation, payment and
cancellation. The dashboard figures change accordingly.

| Step | Screenshot |
|---|---|
| 1. Dashboard before | [flow-01-dashboard-before.png](docs/screenshots/flow-01-dashboard-before.png) |
| 2. Slot free before booking | [flow-02-courts-before.png](docs/screenshots/flow-02-courts-before.png) |
| 3. Form with live price estimate | [flow-03-booking-form-filled.png](docs/screenshots/flow-03-booking-form-filled.png) |
| 4. Booking created (confirmed, unpaid) | [flow-04-booking-created.png](docs/screenshots/flow-04-booking-created.png) |
| 5. Slot now unavailable | [flow-05-courts-after-booking.png](docs/screenshots/flow-05-courts-after-booking.png) |
| 6. Dashboard after booking | [flow-06-dashboard-after-booking.png](docs/screenshots/flow-06-dashboard-after-booking.png) |
| 7. Simulated payment recorded | [flow-07-payment-recorded.png](docs/screenshots/flow-07-payment-recorded.png) |
| 8. Dashboard after payment | [flow-08-dashboard-after-payment.png](docs/screenshots/flow-08-dashboard-after-payment.png) |
| 9. Cancelled with automatic refund | [flow-09-booking-cancelled-refunded.png](docs/screenshots/flow-09-booking-cancelled-refunded.png) |
| 10. Refund in the ledger | [flow-10-payments-refund.png](docs/screenshots/flow-10-payments-refund.png) |
| 11. Slot released | [flow-11-courts-slot-released.png](docs/screenshots/flow-11-courts-slot-released.png) |
| 12. Dashboard after cancellation | [flow-12-dashboard-after-cancellation.png](docs/screenshots/flow-12-dashboard-after-cancellation.png) |

Mobile views:
[dashboard](docs/screenshots/11-mobile-dashboard.png) ·
[new booking](docs/screenshots/12-mobile-new-booking.png).
A machine-readable list with captions is in
[docs/screenshots/index.json](docs/screenshots/index.json).

## Features

### Pages

| Page | What it does |
|---|---|
| **Dashboard** | KPIs from the database: total, confirmed, paid, unpaid and cancelled bookings; available courts; booked revenue; gross collected; refunded; net collected; outstanding; cancellation rate. It also shows booking and revenue trends, court utilisation, popular courts, upcoming bookings, recent activity and latest transactions. |
| **Available Courts** | An hour-by-hour grid for any date. Each slot is shown as free, booked or past, with the off-peak or peak price. |
| **New Booking** | A booking form with server-side validation and a live SAR price estimate. |
| **Manage Bookings** | Search by reference, name or phone, and filter by status, payment, court and date range. Opens the detail, edit and cancel actions. |
| **Payments and Transactions** | A ledger of simulated payments and refunds, filterable by type and date. |
| **Reports and Analytics** | Period reports with date filters: booking and revenue trends, utilisation, hourly demand, popular courts and a ledger integrity audit. It also has CSV exports of bookings, payments, refunds and court utilisation. |
| **Software Quality Metrics** | The six measurement techniques with their calculations. Each value is tagged as *measured*, *classified* or *estimated*. |

### CSV exports

The application exports its operational data as CSV. Every export uses the
same filters as the page it comes from.

| Export | URL | Contents |
|---|---|---|
| Bookings | `/reports/bookings.csv?from=…&to=…` | every booking played in the period, with court, time, fictional customer, price, status and payment status |
| Payments and refunds | `/payments/export.csv?from=…&to=…` | the simulated ledger: payment and refund rows, method, amount, signed ledger effect and the payment each refund reverses |
| Payments only / refunds only | `/payments/export.csv?kind=payment` · `?kind=refund` | the same ledger, filtered by type |
| Court utilisation | `/reports/utilisation.csv?from=…&to=…` | per court: bookings, booked hours, capacity, utilisation % and booked value |

- **Where to find them:** buttons on the **Reports** page export the selected
  period. The **Payments** page exports the current filter.
- **Spreadsheet safety:** text cells beginning with `=`, `+`, `-` or `@` are
  prefixed with `'` to prevent spreadsheet formula injection. Numeric cells,
  such as refund amounts, stay numeric.
- **Samples:** example files produced from the fictional demo data are in
  [`docs/sample_exports/`](docs/sample_exports).

### Booking rules

- Courts open from 08:00 to 24:00.
- Bookings are whole hours, 1 to 4 hours long, and can be made up to 60 days
  ahead.
- Times that have already passed cannot be booked. Bookings that have already
  started cannot be edited or cancelled.
- Overlapping bookings on the same court are rejected. Courts under
  maintenance cannot be booked.
- Prices use each court's off-peak and peak hourly rates; peak hours start at
  17:00. Prices are calculated on the server in whole SAR.

| Court | Surface | Off-peak / hour | Peak / hour |
|---|---|---|---|
| Court 01, Court 02 | Indoor | SAR 120 | SAR 150 |
| Court 03, Court 04 | Outdoor | SAR 90 | SAR 110 |
| Court 05 | Outdoor (under maintenance) | SAR 80 | SAR 100 |

### Payment rules (simulated)

- A booking can be paid in full once, by cash, card terminal or bank transfer.
  All three methods are simulated.
- Duplicate payments are blocked by:
  - an idempotency key on every payment form;
  - a check inside the database transaction;
  - a partial unique index that allows only one captured payment per booking.
- Cancelling a paid booking refunds the exact amount and releases the slot.
- If an edit to a paid booking changes the price, the old payment is refunded
  and the booking becomes unpaid, so it can be paid again at the new price.

### Integrity safeguards

1. **Transactions:** every change runs in a `BEGIN IMMEDIATE` SQLite
   transaction.
2. **Overlap checks:** overlaps are checked in Python, and SQLite triggers
   reject overlapping confirmed bookings. The triggers still protect the data
   if the Python check is bypassed (this is tested).
3. **Integrity audit:** the Reports page runs SQL checks and shows pass or
   fail for each: overlapping confirmed bookings, bookings with more than one
   captured payment, paid bookings without a payment, cancelled paid bookings
   without a refund, and the ledger balance (net collected minus the value of
   paid bookings).
4. **Activity log:** every create, edit, cancel, payment and refund is
   recorded.

### Public-demo protections

These protections are enabled automatically and configured through
environment variables.

| Protection | Detail |
|---|---|
| Same-origin check | A POST whose `Origin` header names another site is rejected with **403**. |
| Rate limit | POST requests are limited per client IP (default 60 per minute) and answered with **429** above the limit. |
| Security headers | `Content-Security-Policy` (no inline scripts, `frame-ancestors 'none'`), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`. |
| Input limits | Request bodies are capped at 16 KB. Every field is validated on the server. |
| Error handling | Unexpected errors show a friendly page. Stack traces are never sent to the browser. |
| Safe CSV export | Cells that start with `=`, `+`, `-` or `@` are neutralised to prevent spreadsheet formula injection. |
| Database location | SQLite runs in WAL mode, and the database file lives outside the static-file directory. |

The demo has **no login**: anyone with the URL can create and cancel
fictional bookings. This is intended for a course demonstration and is
listed under [limitations](#limitations).

## Architecture

```mermaid
flowchart LR
    B[Browser] -->|HTTP GET / POST| S[server.py<br/>routing, PRG, security]
    S --> P[web/pages.py<br/>reports.py<br/>quality_page.py]
    S --> D[Domain services<br/>bookings.py · payments.py<br/>analytics.py · validation.py · pricing.py]
    D -->|BEGIN IMMEDIATE| DB[(SQLite<br/>courts · bookings<br/>transactions · activity_log)]
    Q[quality/ toolkit] -->|JSON, PNG| R[docs/analysis/]
    P -->|reads| R
```

- **No framework, no runtime dependencies.** The app uses only the Python
  standard library. `http.server.ThreadingHTTPServer` serves the pages, and
  every request opens its own SQLite connection.
- **Post/Redirect/Get.** Every form POST ends in a redirect, so refreshing a
  page never repeats an action. Success and error notices travel in the query
  string.
- **Server-rendered charts.** Charts are inline SVG with tooltips. Each chart
  has a "View data table" fallback for accessibility.
- **Injectable clock.** Every service accepts a `now` argument, so tests are
  deterministic.

## Running locally

Requirements: **Python 3.10 or newer** (3.12 recommended). There is nothing to
install for the application itself.

```sh
git clone https://github.com/abdullah-t1d/padel.git
cd padel
python app.py
```

Open <http://127.0.0.1:8000>.

- On first launch, the app creates `padel.db` and adds about 130 fictional
  demonstration bookings.
- Stop the server with **Ctrl+C**.
- To start over, stop the server and delete `padel.db`.

Useful options:

```sh
python app.py --port 8080         # different port
python app.py --db /tmp/demo.db   # different database file
python app.py --no-seed           # start with an empty database
```

## Configuration

All settings are read from environment variables (see
[`padel_desk/settings.py`](padel_desk/settings.py) and
[`.env.example`](.env.example)):

| Variable | Default | Purpose |
|---|---|---|
| `PORT` | `8000` | TCP port. Railway sets this automatically. |
| `HOST` | `0.0.0.0` if `PORT` is set, otherwise `127.0.0.1` | Interface to bind. |
| `DATABASE_PATH` | `./padel.db` | SQLite file. Point it at a persistent volume in production. |
| `SEED_DEMO_DATA` | `true` | Add fictional demo bookings when the database is empty. |
| `APP_UTC_OFFSET` | system local time | Business-time offset in hours. Use `3` for Saudi Arabia, because cloud servers run on UTC. |
| `RATE_LIMIT_PER_MINUTE` | `60` | Maximum POST requests per client IP per minute. `0` disables the limit. |
| `TRUST_PROXY` | `false` | Read the client IP from `X-Forwarded-For`. Set to `true` behind Railway's proxy. |

## Deploying to Railway

The repository is ready for [Railway](https://railway.com). The deploy
settings are in [`railway.json`](railway.json):

- **Start command:** `python app.py`
- **Health check:** `/health`
- **Restart policy:** restart on failure.

The repository also includes `requirements.txt` and `.python-version`
(Python 3.12).

1. In Railway, create a project from this GitHub repository.
2. Add a **volume** to the service and mount it at `/data`. Without a volume,
   the SQLite file is lost on every redeploy.
3. Set these variables on the service:

   ```
   DATABASE_PATH=/data/padel.db
   APP_UTC_OFFSET=3
   TRUST_PROXY=true
   SEED_DEMO_DATA=true
   ```

4. Under **Settings → Networking**, select **Generate Domain**. Railway
   provides `PORT`, and the app binds to `0.0.0.0` automatically.
5. Open `https://<your-domain>/health`. It should return `{"status": "ok", …}`.

If the service was created with the Railway CLI, Railway may not apply
`railway.json` on its own. In that case, set the start command
(`python app.py`), the health check path (`/health`) and the restart policy
under the service's **Settings → Deploy**.

The live demo above was deployed this way and checked on 2026-12-10:
- **Pages:** every page, the CSV exports and the flowgraph images return 200.
- **Booking flow:** one booking went through creation, simulated payment, then
  cancellation and refund, and the dashboard figures updated at each step.
- **Rejected requests:** overlapping bookings return 409, invalid input 400,
  cross-site POSTs 403, and the 61st POST in a minute 429.
- **Persistence:** after a redeploy, the test booking was still there and the
  demo data was not seeded a second time.

Check your Railway plan's pricing before you deploy. Volumes and always-on
services may need a paid plan or trial credit.

## Testing

```sh
python -m unittest discover -s tests -t . -v      # all tests
python -m pip install -r requirements-dev.txt
python -m quality.run_tests                        # tests with statement and branch coverage
```

The suite covers these areas:

| Area | Examples |
|---|---|
| Validation | valid input, each invalid field, boundary hours 08 and 23, 1 and 4 hours, 60 days ahead, past times, phone formats, Arabic names |
| Pricing | off-peak, peak, spanning 17:00, each court rate, SAR formatting |
| Bookings | create, overlap (exact, partial, adjacent), edit, edit of a paid booking, cancel, cannot change a started booking, maintenance court |
| Concurrency | 12 threads racing for one slot (exactly 1 succeeds), concurrent payments (exactly 1 captured), triggers and the unique index blocking a bypassed check |
| Payments | capture, duplicate blocked, idempotent replay, refund on cancel, ledger balance |
| Dashboard | every KPI checked against a hand-built data set, trends, utilisation, date filters, empty database |
| Persistence | data survives reconnecting, constraints and triggers exist |
| Web | every page renders, PRG redirects, 404/400/500 handling, static-file traversal blocked |
| CSV exports | bookings, payments and refunds (signed ledger effect, linked refund), refunds-only filter, utilisation of every court, formula-injection neutralisation |
| Security | settings parsing, security headers, cross-origin POST rejected, rate limit per client |
| Quality toolkit | lecture examples reproduced, hand-counted LOC and Halstead checks, flowgraph cases |

[GitHub Actions](.github/workflows/ci.yml) runs the suite on every push. It
then:

- recomputes the static metrics;
- enforces the thresholds: all tests pass, coverage of at least 90% and
  V(G) of at most 10 for every function;
- smoke-tests the server with Railway-style settings.

## Software quality measurement

The toolkit in [`quality/`](quality) measures the code with the six techniques
required by the course. Every number on the quality page is produced by these
scripts and stored in [`docs/analysis/`](docs/analysis).

```sh
python -m quality.run_all          # everything, about 3 minutes
python -m quality.run_all --quick  # skip the workload and mutation stages
```

| Technique | What is computed | Output |
|---|---|---|
| **GQM** | 6 goals, their questions and 23 metrics with targets, each evaluated automatically | `gqm.json` |
| **Function Points** | Manually counted EI, EO, EQ, ILF and EIF items (complexity from IFPUG matrices) and 14 GSC ratings, giving UFC, TCF and FP | `function_points.json` |
| **COCOMO** | Basic COCOMO with the course constants (organic a = 3.2, b = 1.05, c = 2.5, d = 0.38): effort, duration, staff and cost | `cocomo.json` |
| **LOC** | NCLOC, CLOC, LOC = NCLOC + CLOC, blank lines, comment density, executable statements and bytes, per file and per scope | `loc.json` |
| **Halstead** | n₁, n₂, N₁, N₂, n, N, V, D, E and T = E/18 for every function, with full operator and operand tables for the key functions | `halstead.json` |
| **Flowgraphs** | Control-flow graphs, V(G) = E − N + 2P checked against the predicate count (P + 1, generalised for multi-way nodes) and a source-level decision count, basis paths and flowgraph images | `cyclomatic.json`, `flowgraphs/` |

Supporting evidence:

- Maintainability Index
- statement and branch coverage
- a 23-requirement traceability matrix
- a performance and reliability workload against the real HTTP server
- a 14-mutant mutation check.

**SourceMonitor** is installed on the development machine but supports only
C, C++, C#, VB.NET, Delphi, Java, VB6 and HTML. It could not measure this
Python code base, so all metrics come from the reproducible scripts above.

All results are also written as CSV tables to
**[docs/analysis/csv/](docs/analysis/csv)**, one or more files per
technique, plus test results and coverage. The CSV files are derived from
the JSON of the same run, and a unit test checks that they agree.

Every formula and constant was checked against the lecture slides, and each
lecture worked example is reproduced as a unit test. See
**[docs/analysis/VERIFICATION.md](docs/analysis/VERIFICATION.md)**.

## Measurement results

These are the values from the final run of `python -m quality.run_all`
(2026-12-10, Python 3.13.2 on Windows 11, development laptop). The complete
figures and calculations are in
[docs/analysis/METRICS.md](docs/analysis/METRICS.md). CSV versions are in
[docs/analysis/csv/](docs/analysis/csv).

Each value is tagged as **measured** (observed by running the code),
**classified** (counted with judgement) or **estimated** (model output).

| Area | Result | Kind |
|---|---|---|
| Automated tests | **133 / 133 passed** (0 failed, 0 errors) | measured |
| Coverage (coverage.py) | statements **98.31%**, branches **92.66%**, combined **97.25%** | measured |
| Requirements traceability | **23 / 23** functional requirements covered by passing tests | classified |
| Mutation check | **14 / 14** injected faults detected | measured |
| LOC, application (Python + CSS/JS) | NCLOC **2,389**, CLOC **235**, LOC = NCLOC + CLOC = **2,624**, comment density **9.0%** | measured |
| Function Points | UFC **116**, ΣFᵢ = 31, TCF = 0.65 + 0.01 × 31 = **0.96**, FP = **111.36** | classified |
| COCOMO (organic, a = 3.2, b = 1.05) | E = 3.2 × 2.389^1.05 = **7.99 person-months**, TDEV **5.51 months**, staff **1.45**, cost ≈ **SAR 119,800** (at an assumed SAR 15,000 per person-month) | estimated |
| Halstead, `find_conflicts` | n₁ = 17, n₂ = 14, N₁ = 31, N₂ = 21; V = **257.62**, D = **12.75**, E = **3,284.63**, T ≈ **182.5 s** | measured |
| Cyclomatic complexity | 178 functions, mean V(G) **3.04**, max **10** (`bookings_list`), **0** functions above 10 | measured |
| Maintainability Index | mean **112.16**, minimum **69.46**; no function below 65 | measured |
| Performance (8 concurrent clients) | worst page p95 **37.39 ms**, booking creation p95 **29.83 ms**, **163.1 requests/s** | measured |
| Reliability workload | 600 operations: **0** failures, **0** server errors; 63/63 conflicting requests and 65/65 invalid inputs rejected; integrity audit passed | measured |
| GQM | **22 of 23** metrics meet their targets. The miss is comment density: 8.96% against a 10% target. | mixed |

Halstead and V(G) for the six key functions are in METRICS.md, with operator
and operand tables in `halstead.json` and `csv/halstead_key_tokens.csv`.
Flowgraph images are in
[docs/analysis/flowgraphs/](docs/analysis/flowgraphs).

**Measurement-driven improvements.** The measurements led to four changes
during the project, each recorded in
[`quality/improvement_history.json`](quality/improvement_history.json):

1. Five functions with V(G) above 10 were refactored.
2. A test was added after the mutation check found a surviving mutant.
3. The workload harness was corrected twice, because it had misclassified
   correct outcomes as failures.

## Repository layout

```
app.py                     entry point (python app.py)
padel_desk/                application package
  config.py  errors.py  settings.py
  db.py                    schema, triggers, transactions
  validation.py  pricing.py  bookings.py  payments.py  analytics.py  activity.py  seed.py
  web/                     server.py, pages.py, reports.py, quality_page.py, charts.py, layout.py
static/                    style.css, app.js, favicon.svg
tests/                     unit, integration, concurrency, web and security tests
quality/                   measurement toolkit (LOC, Halstead, CFG, FP, COCOMO, MI, GQM, workload, mutation)
scripts/                   capture_screenshots.py (Playwright)
docs/analysis/             all measurement results (JSON), flowgraphs, test log, coverage, VERIFICATION.md
docs/analysis/csv/         the same results as CSV tables (GQM, LOC, FP, COCOMO, Halstead, V(G), tests)
docs/sample_exports/       application CSV exports produced from the fictional demo data
docs/screenshots/          Playwright screenshots
.github/workflows/ci.yml   continuous integration
railway.json               Railway deployment settings
```

## Limitations

- **No authentication or roles.** The public demo lets any visitor create and
  cancel fictional bookings. A real deployment would need staff login and
  CSRF tokens, not only the same-origin check.
- **Simulated payments only.** There is no payment gateway, no partial
  payments and no real money movement.
- **Single process with SQLite.** This is suitable for one front desk, not
  for horizontal scaling. Rate-limit counters are in memory and reset on
  restart.
- **Whole-hour bookings only,** between 08:00 and 24:00, and one business time
  zone set by `APP_UTC_OFFSET`.
- **No push updates.** The dashboard refreshes on navigation or reload.
- **Comment density** of the application code (8.96%) is below the project's
  10% target. This is reported as *not met* in the GQM evaluation.
- **COCOMO and Function Points are estimates and classifications,** not
  measurements. COCOMO is calibrated on industrial projects, and FP counting
  involves judgement.
- **Python-adapted Halstead counts.** The course gives Halstead counting rules
  for C; the Python adaptation is documented but makes the values not
  directly comparable with C programs.
- **Measured workload results depend on the machine.** The figures above were
  measured on the development laptop.

## Academic integrity and data

All customer names and phone numbers are fictional and generated by
[`padel_desk/seed.py`](padel_desk/seed.py). This repository does not contain:

- course lecture files;
- student ID numbers;
- secrets;
- runtime databases.
