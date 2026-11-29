# Sarawak Tourism Information System (STIS)

**SWE30003 — Software Architectures and Design | Assignment 3 | Group 5**

A Flask-based tourism information prototype for Sarawak. The application supports four main workflows: discovering and comparing tourism listings, booking and simulated payment, tourist reviews and staff moderation, and provider listing submissions with staff approval or rejection.

## Implemented features

| Scenario | Capabilities |
| --- | --- |
| 1. Search and comparison | Anonymous browsing, search validation, category/location/price/date/accessibility filters, nearest matches, multilingual listing names, listing details and comparisons of 2–4 listings. |
| 2. Booking and payment | Tourist sign-in, availability checks, alternative listings, provisional holds, accommodation capacity, simulated payment decline and retry, signed notification verification, duplicate prevention, atomic local confirmation, booking history, automatic hold expiry and reservation recovery. |
| 3. Reviews and moderation | Tourist review submission, rating and text validation, one review per tourist per listing, flagged-word screening, staff publish/hold/reject decisions, rating updates, auditing and simulated notifications. |
| 4. Provider submissions | Public provider update form, field validation, pending submissions, staff sign-in, approval/rejection with reason, provider verification, audit records and simulated notifications. |

## Technology and coding standards

- Python (3.11 recommended; Ruff targets Python 3.9).
- Flask, Jinja2 and Bootstrap 5.
- SQLite for persistent entities; an in-memory sample store for listings.
- pytest for unit and application integration tests; Ruff for linting and formatting.
- Python naming and style conventions based on [PEP 8](https://peps.python.org/pep-0008/) and docstring conventions based on [PEP 257](https://peps.python.org/pep-0257/). Ruff's configured line length is 88 characters.

## Setup

Run the commands from the repository root (the folder containing `main.py`).

### Windows (PowerShell)

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The commands below use the virtual environment's Python directly, so activating a PowerShell script is not required.

### macOS / Linux

```bash
python3 --version
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## Run the application

**Windows (PowerShell):**

```powershell
.\.venv\Scripts\python.exe main.py
```

**macOS / Linux:**

```bash
.venv/bin/python main.py
```

Open [http://127.0.0.1:5000/](http://127.0.0.1:5000/). Press `Ctrl+C` in the server terminal to stop the application.

Use `main.py` for demonstrations. It starts the periodic hold-expiry worker, disables Flask's reloader to avoid duplicate workers, and stops the worker and closes the database at shutdown. Running `flask run` alone does not start that worker.

### Configuration

Set environment variables before starting the server. No `.env` file is required by the current configuration loader.

| Variable | Default | Purpose |
| --- | --- | --- |
| `TOURISM_DB` | `tourism.db` | SQLite database file |
| `HOLD_MINUTES` | `15` | Duration of an unpaid reservation hold |
| `HOLD_CHECK_SECONDS` | `30` | Background expiry check interval |
| `SECRET_KEY` | Development default | Flask session signing key |
| `PAYMENT_SECRET` | Development default | Simulated payment notification signing key |

Use a new database filename for a clean demonstration rather than deleting existing project data:

```powershell
$env:TOURISM_DB = "assignment3-demo.db"
.\.venv\Scripts\python.exe main.py
```

On macOS/Linux, use `TOURISM_DB=assignment3-demo.db .venv/bin/python main.py`. Choose an unused filename if repeating a demonstration.

## Application pages

The following links work while the local server is running. Booking, payment and submission detail URLs contain generated references; follow the application's buttons to reach those pages.

| Page | URL |
| --- | --- |
| Home | [Home](http://127.0.0.1:5000/) |
| Search | [Search](http://127.0.0.1:5000/search) |
| Accommodation search | [Accommodation](http://127.0.0.1:5000/search?category=Accommodation) |
| Comparison example | [Compare four listings](http://127.0.0.1:5000/compare?ids=1&ids=2&ids=3&ids=4) |
| Tourist sign-in | [Sign in](http://127.0.0.1:5000/tourist/sign-in) |
| Bako Homestay | [Listing 1](http://127.0.0.1:5000/listing/1) |
| Booking form | [Book Bako Homestay](http://127.0.0.1:5000/listing/1/book) |
| Booking history | [My bookings](http://127.0.0.1:5000/tourist/bookings) |
| Review form example | [Kuching Laksa Stall reviews](http://127.0.0.1:5000/listing/6#reviews) |
| Provider submission | [For businesses](http://127.0.0.1:5000/provider/submit) |
| Staff sign-in | [Staff sign-in](http://127.0.0.1:5000/staff/sign-in) |
| Review moderation | [Staff reviews](http://127.0.0.1:5000/staff/reviews) |
| Listing submissions | [Staff submissions](http://127.0.0.1:5000/staff/submissions) |

## Demonstration accounts and test data

All accounts and transactions below are for the local prototype only. Do not enter actual payment credentials or reuse real passwords. The staff accounts are seeded at startup; Tourist accounts are created or retrieved through simulated sign-in.

| Role | Name / email | Demo password | Simulated code |
| --- | --- | --- | --- |
| Tourist | Demo Tourist / `demo@example.com` | Not required | Not required |
| Management Team | `aisyah@stb.my` | `Kuching2026` | `123456` |
| System Administrator | `daniel@stb.my` | `Admin2026!` | `654321` |

The Management Team account can moderate reviews and approve/reject submissions; the System Administrator account can demonstrate that those management operations are refused to an unauthorised role.

### Scenario 1 — Search and compare

1. Open Search. Enter check-in 17 December 2026 and check-out 15 December 2026 to demonstrate invalid date validation.
2. Correct the dates, choose Accommodation, near Sibu and Ramp accessibility, then search for nearest matches.
3. Clear location, dates and accessibility filters. Select the four accommodation listings and compare them.
4. Return to the results and change the selection to three listings.

### Scenario 2 — Booking and payment

1. Open Bako Homestay and click **Book now**. Sign in as a Tourist.
2. Enter an invalid date range, then try 12–14 December 2026 (12 December is blocked for reservation reference R1).
3. Correct the dates to 15–17 December 2026. A fresh database should allow a provisional hold with a simulated RM360 quote.
4. Start payment, simulate a decline, retry with success and show the confirmed booking, both payment attempts and zero outstanding balance.
5. Replay the final notification and confirm that no additional payment is recorded.
6. Open My bookings; sign out and sign in again with the same email to retrieve the booking.
7. Optional capacity demonstration: Bako Homestay has four units. With one confirmed reservation and three active holds for the same dates, a fifth request should be refused.

For an expiry demonstration, stop the server and use a fresh database with temporary settings:

```powershell
$env:TOURISM_DB = "expiry-demo.db"
$env:HOLD_MINUTES = "1"
$env:HOLD_CHECK_SECONDS = "2"
.\.venv\Scripts\python.exe main.py
```

Create a valid reservation, leave it unpaid and refresh after the hold expires. The booking should show Expired. Stop the server and remove the temporary configuration:

```powershell
Remove-Item Env:HOLD_MINUTES
Remove-Item Env:HOLD_CHECK_SECONDS
Remove-Item Env:TOURISM_DB
```

### Scenario 3 — Reviews and moderation

1. Sign in as a Tourist and open the reviews section of a listing (e.g. Kuching Laksa Stall).
2. Try feedback shorter than 20 characters. A valid review requires a rating from 1 to 5 and 20–20,000 characters of feedback.
3. Submit a fictional review containing a flagged term such as `scam` (e.g. `I was concerned about a possible scam, but the staff clarified the pricing.`).
4. Sign in as Management Team and open Staff reviews. Place the flagged review on hold, then publish it, or demonstrate rejection with a reason on another review.
5. Check the public review, rating summary and moderation audit. Each Tourist can submit only one review per listing; use a new demo account or fresh database when repeating the scenario.

### Scenario 4 — Provider submissions

1. Open For businesses. Submit incomplete or invalid business information and show validation errors.
2. For a valid update, use registration `SSM-202401`, email `owner@laksa.my`, listing Kuching Laksa Stall and proposed opening hours `7am-3pm`.
3. Confirm that the submission is Pending and the public listing still displays `7am-2pm`.
4. Sign in as Management Team, open Staff submissions and reject the request with a reason. Submit another valid request and approve it.
5. Verify the changed opening hours, verification details, audit entries and simulated notifications, then sign out.

## Compilation, testing and quality checks

Run these from a second terminal in the repository root. The following examples are for Windows PowerShell; on macOS/Linux, replace `.\.venv\Scripts\python.exe` with `.venv/bin/python`.

```powershell
.\.venv\Scripts\python.exe -m compileall -f app tests main.py
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```

Targeted scenario tests:

```powershell
# Scenario 1
.\.venv\Scripts\python.exe -m pytest tests/test_listing.py tests/test_search_validation.py -v
# Scenario 2
.\.venv\Scripts\python.exe -m pytest tests/test_booking_payment.py tests/test_booking_routes.py tests/test_reservation_infrastructure.py tests/test_capacity_recovery.py tests/test_tourist_booking_integration.py -v
# Scenario 3
.\.venv\Scripts\python.exe -m pytest tests/test_tourist.py tests/test_review.py tests/test_review_manager.py tests/test_review_routes.py -v
# Scenario 4
.\.venv\Scripts\python.exe -m pytest tests/test_listing_submission.py tests/test_staff_member.py tests/test_listing_manager.py tests/test_listing_admin_routes.py -v
# Shared skeleton
.\.venv\Scripts\python.exe -m pytest tests/test_skeleton.py -v
```

Record actual test and lint results for the final submission. The checks above do not guarantee a passing suite; run them against the final submitted code. `ruff format --check` reports formatting differences without modifying files.

## Architecture and repository structure

```text
app/
  domain/           Entities, listing hierarchy, validation and state rules
  services/         Catalogue, booking, payment, review and listing managers
  infrastructure/   SQLite, gateways, audit/activity logs, reservation records,
                    and hold-expiry worker
  web/              Flask blueprints, Jinja templates and static assets
  bootstrap.py      Composition root and shared application context
  config.py         Environment-based runtime configuration
  __init__.py       Flask application factory
tests/              Unit and Flask integration tests
main.py             Development server and expiry-worker lifecycle
requirements.txt    Runtime and development dependencies
pyproject.toml      Ruff configuration
```

`SystemBootstrapper` creates shared dependencies and supplies them through `AppContext`. Flask routes obtain these services from `app.extensions["tourism"]`. The domain classes enforce business rules; managers coordinate workflows and infrastructure; templates render the user interface.

The SQLite `objects` table stores `type`, `id` and JSON `data`, with `(type, id)` as its primary key. Accounts, bookings, payments, reservation records, reviews, submissions and audit/activity records use this persistence mechanism. The sample listing catalogue is shared in memory rather than persisted as relational listing tables.

## Prototype limitations

- Identity, reservation, payment and email services are simulated. No real financial transactions or email delivery occur.
- Listing field changes are held in memory and are reset on server restart. Simulated email outbox entries are also in memory.
- Each booking reserves one interchangeable accommodation unit; transport reservations use single-slot capacity.
- Atomic payment confirmation applies to the shared SQLite simulator, not distributed external services. Replaying an unsuccessful persistence attempt depends on the browser session and a valid hold.
- The expiry worker and capacity synchronisation are intended for a single application process.
- Report generation, listing export and a complete tourist data deletion workflow are not implemented.
- Dependencies are not version-pinned. The debug development server, seeded demo credentials and development signing keys are not suitable for public production deployment.

## Assignment submission

Use the accompanying Assignment 3 report for the detailed object-oriented design, changes from Assignment 2, CRC cards, interaction scenarios and execution evidence. The final compiled video and test results should reflect the exact submitted version of the repository.
