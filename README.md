# Padel Desk | Software Quality and Metrics

An academic padel court booking and simulated payment management system for the Software Quality and Metrics course, supervised by Dr. Mohammed Taher.

**Team:** Abdullah Alahmadi · Osama Alghamdi

## Features
- Court availability, booking creation, editing, search and cancellation.
- Server-side pricing, input validation and transactional overlap prevention.
- Simulated payments, duplicate-payment protection and automatic simulated refunds on cancellation or editing.
- Dashboard and reports driven by SQLite records, including booking totals, booked revenue, collected payments, refunds and recent activity.

## Run locally
Requires Python 3.10+; no third-party application dependencies.

```sh
python app.py
```
Open http://127.0.0.1:8000. The first launch creates a SQLite database and fictional demonstration bookings. Stop with Ctrl+C. To reset the demo, stop the server and delete `padel.db`.

## Demonstration
1. Select tomorrow on Courts and check 16:00–18:00. Court 01 is reserved by a demo booking.
2. Book Court 04 for two hours (SAR 180). View the updated dashboard.
3. In Bookings, select **Demo pay**. The dashboard shows a paid booking and SAR 180 collected.
4. Cancel the reservation. The slot is released and the simulated payment is refunded. The activity log retains all events.
5. Try an overlapping reservation on Court 01; it is rejected.

Editing a paid booking refunds the old amount before a new demo payment can be made. No real funds or card data are involved.

## Quality analysis
```sh
python -m unittest -v
python metrics.py
```
The complete local project package contains actual test logs, source measurements, flowgraphs, screenshots and the course report. The dashboard updates on navigation or reload, not by a real-time push channel.

## Academic scope
Local single-user demo only: no authentication, production hosting or payment provider. Whole-hour reservations between 08:00 and 24:00, up to four hours; past dates are blocked, but elapsed hours today are not. SourceMonitor was not available; source metrics were calculated reproducibly using Python. The course-specific metric conventions should be checked against the lecture slides.
