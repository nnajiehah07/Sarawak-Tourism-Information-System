"""Search, compare and detail pages for Scenario 1 (Nicholina)."""
from datetime import date
from flask import Blueprint, current_app, render_template, request
from app.domain.listing import ListingCategory
from app.services.listing_catalogue import ListingCatalogue, SearchCriteria
from app.services.sample_listings import SampleStore, NoLog

search_bp = Blueprint("search", __name__)

PLACES = {"Kuching": (1.5535, 110.3593), "Bako": (1.7167, 110.4500),
          "Miri": (4.3995, 113.9914), "Sibu": (2.2870, 111.8300)}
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
    errors = []
    category = None
    if f.get("category"):
        try:
            category = ListingCategory(f["category"])
        except ValueError:
            errors.append("Unknown category.")
    max_price = None
    if f.get("max_price"):
        try:
            max_price = float(f["max_price"])
        except ValueError:
            errors.append("Max price must be a number.")
    criteria = SearchCriteria(
        keywords=f.get("keywords", "").split(), category=category,
        near=PLACES.get(f.get("near")), radius_km=30, max_price=max_price,
        check_in=_date(f.get("check_in"), "Check-in", errors),
        check_out=_date(f.get("check_out"), "Check-out", errors),
        accessibility=f.getlist("accessibility"),
        language=f.get("language", "en"))
    return criteria, errors


@search_bp.route("/search")
def search():
    f = request.args
    searched = bool(f)
    errors, results, exact = [], [], True
    if searched:
        criteria, errors = _parse(f)
        if not errors:
            try:
                results, exact = _catalogue().find_listings(criteria)
            except ValueError as error:
                errors.append(str(error))
    return render_template("search.html", f=f, searched=searched,
                           errors=errors, results=results, exact=exact,
                           lang=f.get("language", "en"),
                           categories=ListingCategory, places=PLACES)


@search_bp.route("/compare")
def compare():
    ids = [int(i) for i in request.args.getlist("ids") if i.isdigit()]
    listings = [l for l in (_catalogue().get_listing(i) for i in ids) if l]
    rows, keys, error = [], [], None
    try:
        rows = _catalogue().build_comparison(listings)
        keys = ["name"] + sorted(k for k in rows[0] if k != "name")
    except ValueError as e:
        error = str(e)
    return render_template("compare.html", rows=rows, keys=keys, error=error)


@search_bp.route("/listing/<int:listing_id>")
def detail(listing_id):
    listing = _catalogue().get_listing(listing_id)
    if listing is None:
        return render_template("listing.html", listing=None), 404
    return render_template("listing.html", listing=listing,
                           permits=getattr(listing, "permits", []))