"""Search, compare and detail pages for Scenario 1 (Nicholina)."""

from datetime import date
from math import isfinite

from flask import Blueprint, current_app, render_template, request

from app.domain.listing import ListingCategory
from app.services.listing_catalogue import ListingCatalogue, SearchCriteria
from app.services.sample_listings import NoLog, SampleStore
from app.services.search_options import CATEGORIES, LANGUAGE_OPTIONS, sanitize_keywords

search_bp = Blueprint("search", __name__)

PLACES = {
    "Kuching": (1.5535, 110.3593),
    "Bako": (1.7167, 110.4500),
    "Miri": (4.3995, 113.9914),
    "Sibu": (2.2870, 111.8300),
}
PLACE_NAMES = tuple(PLACES)
_default = ListingCatalogue(SampleStore(), NoLog())


def _catalogue():
    """Use the bootstrapped catalogue if there is one, else sample data."""
    return current_app.config.get("catalogue") or _default


def _date(value, label, errors):
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        errors.append(f"{label} is not a valid date.")
        return None


def _parse(f):
    """Parse and validate search form values into criteria and messages."""
    errors = []
    category = None
    if f.get("category"):
        try:
            category = ListingCategory(f["category"])
        except ValueError:
            errors.append("Unknown category.")
    max_price = None
    if f.get("max_price", "").strip():
        try:
            max_price = float(f["max_price"])
            if not isfinite(max_price) or max_price < 0:
                errors.append("Max price must be zero or greater.")
        except ValueError:
            errors.append("Max price must be a number greater than or equal to zero.")
    criteria = SearchCriteria(
        keywords=sanitize_keywords(f.get("keywords", "")),
        category=category,
        near=PLACES.get(f.get("near")),
        radius_km=30,
        max_price=max_price,
        check_in=_date(f.get("check_in"), "Check-in", errors),
        check_out=_date(f.get("check_out"), "Check-out", errors),
        accessibility=f.getlist("accessibility"),
        language=f.get("language", "en"),
    )
    return criteria, errors


@search_bp.route("/search")
def search():
    f = request.args
    searched = bool(f)
    errors, results, exact = [], [], True
    data_error = None
    if searched:
        criteria, errors = _parse(f)
        if not errors:
            try:
                results, exact = _catalogue().find_listings(criteria)
            except ValueError as error:
                errors.append(str(error))
            except Exception:
                current_app.logger.exception("Search data could not be loaded")
                data_error = "We couldn't load listings right now. Please try again."
    return render_template(
        "search.html",
        f=f,
        searched=searched,
        errors=errors,
        results=results,
        exact=exact,
        lang=f.get("language", "en"),
        categories=CATEGORIES,
        places=PLACE_NAMES,
        language_options=LANGUAGE_OPTIONS,
        loading=False,
        data_error=data_error,
    )


@search_bp.route("/compare")
def compare():
    """Render a comparison for the selected listing IDs."""
    ids = [int(i) for i in request.args.getlist("ids") if i.isdigit()]
    listings = [
        listing
        for listing in (_catalogue().get_listing(listing_id) for listing_id in ids)
        if listing
    ]
    rows, keys, error = [], [], None
    try:
        rows = _catalogue().build_comparison(listings)
        keys = ["category", "type", "units", "rating"]
    except ValueError as e:
        error = str(e)
    return render_template("compare.html", rows=rows, keys=keys, error=error)


@search_bp.route("/listing/<int:listing_id>")
def detail(listing_id):
    listing = _catalogue().get_listing(listing_id)
    if listing is None:
        return render_template("listing.html", listing=None), 404
    return render_template(
        "listing.html", listing=listing, permits=getattr(listing, "permits", [])
    )
