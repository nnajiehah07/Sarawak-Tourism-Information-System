"""Scenario 4 pages (Chang Yee): provider submissions and staff approval.

PublicPortal part:      /provider/submit, /provider/submitted/<id>
ManagementConsole part: /staff/sign-in, /staff/sign-out, /staff/submissions,
                        /staff/submissions/<id>/approve and /reject

The pages only pass requests on; ListingManager and the domain classes make
every decision (H4). StaffMember.is_allowed() is checked on every staff
request, not just at sign-in (S3).

Coding standard: PEP 8 (https://peps.python.org/pep-0008/).
"""

from flask import (Blueprint, current_app, flash, redirect, render_template,
                   request, session, url_for)

from app.domain.listing_submission import SubmissionError
from app.domain.staff_member import StaffFunction, StaffMember
from app.services.listing_manager import (EDITABLE_FIELDS, FIELD_LABELS,
                                          FORM_FIELDS)

listing_admin_bp = Blueprint("listing_admin", __name__)


def _ctx():
    return current_app.extensions["tourism"]


def _signed_in_staff():
    staff_id = session.get("staff_id")
    if not staff_id:
        return None
    return _ctx().data_store.load(StaffMember, staff_id)


# --------------------------------------------------------- provider (public)
@listing_admin_bp.route("/provider/submit", methods=["GET", "POST"])
def provider_submit():
    """Public form: no account is needed to submit (A1)."""
    manager = _ctx().listing_manager
    values, errors = {}, {}
    if request.method == "POST":
        values = request.form
        submission, errors = manager.submit(
            values.get("registration_no", ""),
            values.get("provider_email", ""),
            values.get("listing_id", ""),
            {f: values.get(f, "") for f in FORM_FIELDS},
        )
        if submission is not None:
            return redirect(url_for(".provider_submitted",
                                    submission_id=submission.entity_id))
    page = render_template(
        "provider_submit.html", listings=manager.editable_listings(),
        values=values, errors=errors, labels=FIELD_LABELS,
        form_fields=FORM_FIELDS, editable=EDITABLE_FIELDS)
    return page, (400 if errors else 200)


@listing_admin_bp.route("/provider/submitted/<submission_id>")
def provider_submitted(submission_id):
    manager = _ctx().listing_manager
    submission = manager.get_submission(submission_id)
    if submission is None:
        return render_template("provider_submitted.html",
                               submission=None), 404
    return render_template(
        "provider_submitted.html", submission=submission,
        listing_name=manager.listing_name(submission.listing_id),
        current={f: manager.current_value(submission.listing_id, f)
                 for f in submission.changed_fields})


# ------------------------------------------------------------- staff pages
@listing_admin_bp.route("/staff/sign-in", methods=["GET", "POST"])
def staff_sign_in():
    """Password plus second-factor code, with lockout (S2)."""
    error = None
    email = ""
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        code = request.form.get("code", "")
        if not email or not password or not code:
            error = "Enter your email, password and 6-digit code."
        else:
            store = _ctx().data_store
            found = store.find(StaffMember,
                               lambda s: s.email.lower() == email.lower())
            staff = found[0] if found else None
            if staff is not None and staff.is_locked():
                error = ("This account is locked after 5 failed attempts. "
                         "Try again after "
                         f"{staff.locked_until:%H:%M}.")
            elif staff is not None and staff.check_credentials(password,
                                                               code):
                store.save(staff)
                session["staff_id"] = staff.entity_id
                flash(f"Signed in as {staff.display_name()} "
                      f"({staff.role.value}).")
                return redirect(request.args.get("next")
                                or url_for(".staff_submissions"))
            else:
                if staff is not None:
                    store.save(staff)        # keep the failed-attempt count
                error = "Incorrect email, password or code."
    page = render_template("staff_sign_in.html", error=error, email=email)
    return page, (401 if error else 200)


@listing_admin_bp.route("/staff/sign-out")
def staff_sign_out():
    session.pop("staff_id", None)
    flash("You have signed out.")
    return redirect(url_for("home"))


def _staff_or_redirect():
    """Return (staff, None) or (None, response) for a protected page."""
    staff = _signed_in_staff()
    if staff is None:
        return None, redirect(url_for(".staff_sign_in", next=request.path))
    if not staff.is_allowed(StaffFunction.APPROVE_SUBMISSIONS):
        page = render_template("staff_forbidden.html", staff=staff)
        return None, (page, 403)
    return staff, None


@listing_admin_bp.route("/staff/submissions")
def staff_submissions():
    staff, response = _staff_or_redirect()
    if response is not None:
        return response
    ctx = _ctx()
    manager = ctx.listing_manager
    pending = manager.pending_submissions()
    rows = []
    for submission in pending:
        changes = [(FIELD_LABELS.get(field, field.replace("_", " ")),
                    manager.current_value(submission.listing_id, field),
                    value)
                   for field, value in submission.changed_fields.items()]
        rows.append((submission,
                     manager.listing_name(submission.listing_id), changes))
    decided = [(s, manager.listing_name(s.listing_id))
               for s in manager.decided_submissions()]
    outbox = list(reversed(getattr(ctx.email_gateway, "outbox", [])))[:5]
    return render_template(
        "staff_submissions.html", staff=staff, rows=rows, decided=decided,
        audit=ctx.audit_log.entries(limit=8), outbox=outbox)


@listing_admin_bp.route("/staff/submissions/<submission_id>/approve",
                        methods=["POST"])
def approve_submission(submission_id):
    staff, response = _staff_or_redirect()
    if response is not None:
        return response
    try:
        submission = _ctx().listing_manager.approve(submission_id, staff)
        flash(f"Submission {submission.entity_id} approved. The listing now "
              "shows the new details and the provider has been emailed.")
    except (LookupError, SubmissionError, ValueError) as error:
        flash(f"Could not approve: {error}")
    return redirect(url_for(".staff_submissions"))


@listing_admin_bp.route("/staff/submissions/<submission_id>/reject",
                        methods=["POST"])
def reject_submission(submission_id):
    staff, response = _staff_or_redirect()
    if response is not None:
        return response
    try:
        submission = _ctx().listing_manager.reject(
            submission_id, staff, request.form.get("reason", ""))
        flash(f"Submission {submission.entity_id} rejected. The provider "
              "has been emailed the reason.")
    except (LookupError, SubmissionError, ValueError) as error:
        flash(f"Could not reject: {error}")
    return redirect(url_for(".staff_submissions"))
