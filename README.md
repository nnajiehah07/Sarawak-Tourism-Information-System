# Sarawak Tourism Information System

Flask web app for finding Sarawak tourism listings. The public pages include a Home screen, searchable listing results, listing details, and side-by-side comparison.

## Tech stack and coding standard

- Python 3.9+, Flask, Jinja2, and Bootstrap 5.
- pytest for unit and application tests.
- Ruff applies the Python style standard: PEP 8 conventions, 88-character lines, import sorting, and formatting.

## Setup

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
```

## Run

```sh
export FLASK_APP=main
flask run
```

Open http://127.0.0.1:5000. For the standalone development server, run `python3 main.py`.

## Quality checks

```sh
ruff check .
ruff format --check .
pytest
```

## Folder structure

```text
app/
  domain/          Listing and other domain models
  services/        Catalogue, sample data, and search options/rules
  infrastructure/  Persistence adapters and external service gateways
  web/             Flask routes and Jinja templates
tests/             Unit tests
main.py            Flask entry point
requirements.txt   Runtime and development dependencies
pyproject.toml     Ruff lint and formatter configuration
```

Search input validation and filtering live in `SearchCriteria` and `ListingCatalogue`; HTTP parsing/rendering lives in `app.web.search_routes`; shared category, language, and comparison values live in `search_options.py`.
