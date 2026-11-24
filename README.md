# Sarawak Tourism Information System

SWE30003 Software Architectures and Design, Assignment 3 (Design Implementation), Group 5, Swinburne University of Technology Sarawak Campus.

## What the app is for

A web application that helps tourists find and book tourism services in Sarawak, and helps the tourism association manage the information shown. It is the implementation of our Assignment 2 object design.

**Tourists and visitors can:**
- Search and filter listings (accommodation, transport, dining, attractions) in English, Malay or Chinese
- See nearest matches when nothing matches exactly, and compare up to four listings
- Book accommodation or transport with a provisional hold, then pay through a (simulated) payment page
- Write a review (sign-in required), which is held for moderation if it is flagged

**Service providers can:**
- Submit a new listing or an update through a public form (no account needed). Nothing goes live until staff approve it.

**Association staff can:**
- Sign in with password and second factor, with role-based access
- Moderate flagged reviews and approve or reject listing submissions
- View activity reports and audit records

External services (payment, reservation, email, identity) are simulated, so no real accounts or keys are needed.

## Tech stack

- Python 3.9+ and Flask
- Jinja2 templates with Bootstrap
- SQLite, accessed only through the `DataStore` class
- pytest for tests

## Setup

1. Install Python 3.9 or later and check it with `python --version` (use `python3` and `pip3` if needed).
2. Create and activate a virtual environment:
   - Windows: `python -m venv env` then `.\env\Scripts\activate`
   - Mac or Linux: `python3 -m venv env` then `source env/bin/activate`
3. Install the dependencies: `pip install -r requirements.txt`

## Run

- Windows: `set FLASK_APP=main` then `flask run`
- Mac or Linux: `export FLASK_APP=main` then `flask run`

Open http://127.0.0.1:5000/ in a browser. Stop the server with Ctrl+C.

Demo accounts: [fill in after the sample data is created]

## Run the tests

`pytest`

## Project structure

```
app/
  domain/           Listing, Booking, Review, Payment, users ...
  services/         ListingCatalogue, ListingManager, BookingManager ...
  infrastructure/   DataStore, gateways, AuditLog, ActivityLog
  web/              PublicPortal, ManagementConsole, templates
  bootstrap.py      SystemBootstrapper (creates and connects all objects)
tests/
main.py
requirements.txt
```

## Team and ownership

| Member | Owns |
|---|---|
| Nur Najiehah (tech lead) | Project skeleton, DataStore, gateways, SystemBootstrapper |
| Nicholina Sheron | Listing classes, ListingCatalogue, search and compare |
| Muzamil Khan Jakhro | Tourist, StaffMember, sign-in, reviews and moderation |
| Ji Yan Lim | Booking, Payment, BookingManager, PaymentManager |
| Tan Chang Yee | ListingSubmission, ListingManager, AuditLog, ActivityLog, ReportGenerator |

## Git workflow

- `main` must always run. Do not commit to it directly.
- Work on your own branch, for example `feature/nicholina-listing`.
- Open a pull request when a module works. One other member reviews it and Najiehah merges.
- Edit only your own files. Ask Najiehah to change shared files (`bootstrap.py`, `requirements.txt`, base template).
- Run `git pull` before you start and before you push. Never force-push.
- Write clear commit messages, for example `Add Booking.change_status transitions`.
- Follow PEP 8 and comment every class and method.
