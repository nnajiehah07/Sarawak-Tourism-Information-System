"""Scenario 3 pages: tourist review submission and staff moderation."""

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from app.domain.review import ReviewStatus
from app.domain.staff_member import StaffFunction, StaffMember
from app.domain.tourist import Tourist

review_bp = Blueprint("reviews", __name__)


def _ctx():
    return current_app.extensions["tourism"]


def _signed_in_tourist():
    tourist_id = session.get("tourist_id")
    if not tourist_id:
        return None
    return _ctx().data_store.load(Tourist, tourist_id)


def _signed_in_staff():
    staff_id = session.get("staff_id")
    if not staff_id:
        return None
    return _ctx().data_store.load(StaffMember, staff_id)


def render_listing_page(listing, status: int = 200, errors=None, values=None):
    """Render the listing detail page with its reviews and review form."""
    if listing is None:
        return render_template("listing.html", listing=None), 404
    manager = _ctx().review_manager
    page = render_template(
        "listing.html",
        listing=listing,
        permits=getattr(listing, "permits", []),
        reviews=manager.published_reviews(listing.listing_id),
        tourist=_signed_in_tourist(),
        errors=errors or {},
        values=values or {},
    )
    return page, status


def _tourist_for(identity: dict) -> Tourist:
    store = _ctx().data_store
    found = store.find(Tourist, lambda t: t.external_identity == identity["identity"])
    if found:
        return found[0]
    tourist = Tourist(
        name=identity["name"],
        email=identity["email"],
        external_identity=identity["identity"],
    )
    store.save(tourist)
    return tourist


# ---------------------------------------------------------------- tourist (A4)
@review_bp.route("/tourist/sign-in", methods=["GET", "POST"])
def tourist_sign_in():
    """Sign a tourist in through the simulated identity service (A4)."""
    error = None
    values = {"name": "", "email": ""}
    next_page = request.values.get("next") or url_for("home")
    if request.method == "POST":
        values = {
            "name": request.form.get("name", "").strip(),
            "email": request.form.get("email", "").strip(),
        }
        try:
            identity = _ctx().identity_gateway.authenticate(
                f"{values['name']}:{values['email']}"
            )
        except ValueError:
            error = "Enter your name and email address to sign in."
        else:
            tourist = _tourist_for(identity)
            session["tourist_id"] = tourist.entity_id
            flash(f"Signed in as {tourist.display_name()}.")
            return redirect(next_page)
    page = render_template(
        "tourist_sign_in.html", error=error, values=values, next_page=next_page
    )
    return page, (401 if error else 200)


@review_bp.route("/tourist/sign-out")
def tourist_sign_out():
    session.pop("tourist_id", None)
    flash("You have signed out.")
    return redirect(url_for("home"))


@review_bp.get("/listings/<listing_id>/review")
def review_form(listing_id):
    return redirect(f"/listing/{listing_id}#reviews")


@review_bp.post("/listings/<listing_id>/review")
def submit_review(listing_id):
    """Submit a review; clean text publishes at once, doubtful text is flagged (DA7)."""
    tourist = _signed_in_tourist()
    if tourist is None:
        flash("Sign in to write a review.")
        return redirect(url_for(".tourist_sign_in", next=request.path))
    manager = _ctx().review_manager
    values = {
        "stars": request.form.get("stars", ""),
        "text": request.form.get("text", ""),
    }
    review, errors = manager.submit_review(
        tourist, listing_id, values["stars"], values["text"]
    )
    if errors:
        page, status = render_listing_page(
            manager.get_listing(listing_id), status=400, errors=errors, values=values
        )
        return page, status
    if review.status is ReviewStatus.PUBLISHED:
        flash("Thank you. Your review is published and the listing rating is updated.")
    else:
        flash(
            "Thank you. Your review is waiting for the Sarawak Tourism team "
            "to check it before it appears."
        )
    return redirect(url_for("search.detail", listing_id=listing_id, _anchor="reviews"))


# ---------------------------------------------------------------- staff (S3)
def _staff_or_redirect():
    """Return (staff, None) or (None, response) for the moderation page."""
    staff = _signed_in_staff()
    if staff is None:
        return None, redirect(url_for("listing_admin.staff_sign_in", next=request.path))
    if not staff.is_allowed(StaffFunction.MODERATE_REVIEWS):
        return None, (render_template("review_forbidden.html", staff=staff), 403)
    return staff, None


@review_bp.route("/staff/reviews")
def staff_reviews():
    staff, response = _staff_or_redirect()
    if response is not None:
        return response
    ctx = _ctx()
    manager = ctx.review_manager
    queue = [
        (review, manager.listing_name(review.listing_id))
        for review in manager.moderation_queue()
    ]
    decided = [
        (review, manager.listing_name(review.listing_id))
        for review in manager.recent_decisions()
    ]
    outbox = list(reversed(getattr(ctx.email_gateway, "outbox", [])))[:5]
    return render_template(
        "staff_reviews.html",
        staff=staff,
        queue=queue,
        decided=decided,
        audit=ctx.audit_log.entries(limit=8),
        outbox=outbox,
    )


def _decide(review_id: str, decision: str):
    staff, response = _staff_or_redirect()
    if response is not None:
        return response
    try:
        review = _ctx().review_manager.apply_decision(
            review_id, staff, decision, request.form.get("reason", "")
        )
        message = f"Review {review.entity_id} is now {review.status.value}."
        if review.status in (ReviewStatus.PUBLISHED, ReviewStatus.REJECTED):
            message += " The tourist has been emailed."
        flash(message)
    except (LookupError, ValueError, PermissionError) as error:
        flash(f"Could not {decision} the review: {error}")
    return redirect(url_for(".staff_reviews"))


@review_bp.post("/staff/reviews/<review_id>/publish")
def publish_review(review_id):
    return _decide(review_id, "publish")


@review_bp.post("/staff/reviews/<review_id>/reject")
def reject_review(review_id):
    return _decide(review_id, "reject")


@review_bp.post("/staff/reviews/<review_id>/hold")
def hold_review(review_id):
    return _decide(review_id, "hold")
