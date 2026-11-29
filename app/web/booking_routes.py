"""Scenario 2 presentation controllers. All money and identity are simulated."""

from datetime import date
from secrets import compare_digest, token_urlsafe
from uuid import uuid4

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from app.domain.booking import Booking, BookingStatus
from app.domain.tourist import Tourist

booking_bp = Blueprint("booking", __name__)


def _context():
    return current_app.extensions["tourism"]


def _token():
    if "booking_csrf" not in session:
        session["booking_csrf"] = token_urlsafe(32)
    return session["booking_csrf"]


@booking_bp.before_request
def _prepare():
    if request.method == "POST":
        expected = session.get("booking_csrf")
        if not expected or not compare_digest(
            expected.encode(), request.form.get("csrf", "").encode()
        ):
            abort(400, "Invalid form token")
    _context().booking_manager.release_expired_holds()


def _tourist():
    tourist_id = session.get("tourist_id")
    return _context().data_store.load(Tourist, tourist_id) if tourist_id else None


def _sign_in():
    # GET return destination is an application-local URL.
    return redirect(
        url_for("reviews.tourist_sign_in", next=request.full_path.rstrip("?"))
    )


def _owned(booking_id):
    tourist = _tourist()
    booking = _context().data_store.load(Booking, booking_id)
    if tourist is None or booking is None or booking.tourist_id != tourist.entity_id:
        abort(404)
    return booking


@booking_bp.route("/listing/<int:listing_id>/book", methods=["GET", "POST"])
def book(listing_id):
    ctx = _context()
    listing = ctx.catalogue.get_listing(listing_id)
    if listing is None or not getattr(listing, "is_bookable", lambda: False)():
        abort(404)
    tourist = _tourist()
    if tourist is None:
        return _sign_in() if request.method == "GET" else abort(403)
    errors = []
    alternatives = []
    values = (request.form if request.method == "POST" else request.args).to_dict()
    values.update(name=tourist.name, email=tourist.email)
    values.setdefault("language", tourist.preferred_language)
    if request.method == "POST":
        name = tourist.name.strip()
        email = tourist.email.strip()
        language = values.get("language", "en")
        if not name or len(name) > 100 or ":" in name:
            errors.append("Enter a name of 1–100 characters without colons.")
        if (
            len(email) > 254
            or email.count("@") != 1
            or any(c.isspace() for c in email)
            or not all(email.split("@"))
            or "." not in email.split("@")[-1]
        ):
            errors.append("Enter a valid email address.")
        if language not in ("en", "ms", "zh"):
            errors.append("Choose a supported language.")
        try:
            start, end = (
                date.fromisoformat(values.get(k, "")) for k in ("start", "end")
            )
            if end <= start:
                raise ValueError
        except ValueError:
            errors.append("Enter valid dates; end date must be after start date.")
        if not errors:
            try:
                result = ctx.booking_manager.request_booking(
                    tourist, listing, (start, end), receipt_language=language
                )
                if result["available"]:
                    return redirect(
                        url_for(
                            "booking.summary", booking_id=result["booking"].entity_id
                        )
                    )
                alternatives = result["alternatives"]
                errors.append(
                    "Selected dates are unavailable. Change the dates or choose another listing."
                )
            except ValueError as error:
                errors.append(str(error))
    return render_template(
        "booking_form.html",
        listing=listing,
        values=values,
        errors=errors,
        alternatives=alternatives,
        csrf=_token(),
    ), 400 if errors else 200


def _pending_notification(booking):
    attempt = session.get("booking_attempt", {})
    payload = attempt.get("payload")
    return (
        booking.status is BookingStatus.AWAITING_PAYMENT
        and attempt.get("booking") == booking.entity_id
        and payload is not None
        and not any(p.gateway_ref == payload["gateway_ref"] for p in booking.payments)
    )


@booking_bp.get("/tourist/bookings")
def history():
    tourist = _tourist()
    if tourist is None:
        return _sign_in()
    ctx = _context()
    # Booking ownership is authoritative even if an account snapshot is stale.
    bookings = ctx.data_store.find(Booking, lambda b: b.tourist_id == tourist.entity_id)
    bookings.sort(key=lambda b: b.status_history[0]["timestamp"], reverse=True)
    return render_template(
        "booking_history.html", bookings=bookings, catalogue=ctx.catalogue
    )


@booking_bp.get("/booking/<booking_id>")
def summary(booking_id):
    booking = _owned(booking_id)
    listing = _context().catalogue.get_listing(booking.listing_id)
    return render_template(
        "booking_summary.html",
        booking=booking,
        details=booking.to_dict(),
        listing=listing,
        csrf=_token(),
        pending_notification=_pending_notification(booking),
    )


@booking_bp.post("/booking/<booking_id>/pay")
def start_payment(booking_id):
    booking = _owned(booking_id)
    if _pending_notification(booking):
        flash("Replay the last notification before starting another payment.")
        return redirect(url_for("booking.summary", booking_id=booking_id))
    try:
        target = _context().payment_manager.start_payment(booking)
    except ValueError as error:
        flash(str(error))
        return redirect(url_for("booking.summary", booking_id=booking_id))
    session["booking_attempt"] = {"booking": booking_id, "ref": uuid4().hex}
    return redirect(target)


@booking_bp.route("/simulated-payment/<booking_id>", methods=["GET", "POST"])
def simulated_payment(booking_id):
    ctx = _context()
    booking = _owned(booking_id)
    attempt = session.get("booking_attempt", {})
    if attempt.get("booking") != booking_id:
        abort(409, "Start a payment from the booking summary first")
    if request.method == "POST":
        if request.form.get("attempt_ref") != attempt["ref"]:
            abort(409, "This payment page is no longer current")
        outcome = request.form.get("outcome")
        if outcome not in ("paid", "declined"):
            abort(400)
        # Persist the same final notification in this browser session for replay.
        payload = attempt.get("payload")
        if payload is None:
            if booking.status is not BookingStatus.AWAITING_PAYMENT:
                abort(409)
            payload = dict(
                booking=booking_id,
                gateway_ref=attempt["ref"],
                outcome=outcome,
                amount=str(booking.amount_due()),
            )
            payload["signature"] = ctx.payment_gateway.sign(payload)
            attempt["payload"] = payload
            session["booking_attempt"] = attempt
        elif payload["outcome"] != outcome:
            abort(409, "This attempt already has a final outcome")
        try:
            result = ctx.payment_manager.receive_outcome(payload)
            flash(
                {
                    "confirmed": "Payment simulated successfully. Booking confirmed.",
                    "declined": "Payment declined. You may retry before the hold expires.",
                    "duplicate": "Duplicate notification ignored.",
                }[result]
            )
        except (ValueError, RuntimeError) as error:
            flash(str(error))
        return redirect(url_for("booking.summary", booking_id=booking_id))
    if booking.status is not BookingStatus.AWAITING_PAYMENT or attempt.get("payload"):
        return redirect(url_for("booking.summary", booking_id=booking_id))
    return render_template(
        "simulated_payment.html",
        booking=booking,
        attempt_ref=attempt["ref"],
        csrf=_token(),
    )


@booking_bp.post("/booking/<booking_id>/replay")
def replay(booking_id):
    _owned(booking_id)
    attempt = session.get("booking_attempt", {})
    if attempt.get("booking") != booking_id or not attempt.get("payload"):
        abort(409)
    try:
        result = _context().payment_manager.receive_outcome(attempt["payload"])
        flash(
            {
                "duplicate": "Duplicate notification ignored.",
                "confirmed": "Payment simulated successfully. Booking confirmed.",
                "declined": "Payment declined. You may retry before the hold expires.",
            }[result]
        )
    except (ValueError, RuntimeError) as error:
        flash(str(error))
    return redirect(url_for("booking.summary", booking_id=booking_id))
