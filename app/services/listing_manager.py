"""ListingManager: handles provider submissions and staff decisions.

Implements Scenario 4 of the design (Task 6.3.1 with Task 6.2.1 variant 1a):
a provider submits changed details through the public form, the submission
is checked and held as Pending, and a staff member allowed to approve
submissions approves or rejects it. On approval ListingSubmission calls
Listing.apply_changes(fields, staff, date), so only the changed fields are
updated and the verifier and date are recorded (DL3).

Coding standard: PEP 8 (https://peps.python.org/pep-0008/) with PEP 257
docstrings (https://peps.python.org/pep-0257/).
"""

from datetime import date
from typing import Dict, List, Optional, Tuple

from app.domain.listing import ListingCategory
from app.domain.listing_submission import ListingSubmission
from app.domain.service_provider import ServiceProvider
from app.domain.staff_member import StaffFunction

# Which form fields a provider may change for each category, and the
# Listing attribute each one maps to.
EDITABLE_FIELDS: Dict[ListingCategory, Dict[str, str]] = {
    ListingCategory.DINING: {"opening_hours": "hours", "cuisine": "cuisine"},
    ListingCategory.ATTRACTION: {"opening_hours": "opening_hours",
                                 "advisories": "advisories"},
    ListingCategory.TRANSPORT: {"fare": "fare"},
    ListingCategory.ACCOMMODATION: {"units": "units"},
}
FORM_FIELDS = ("opening_hours", "cuisine", "advisories", "fare", "units")
FIELD_LABELS = {
    "opening_hours": "Opening hours", "cuisine": "Cuisine",
    "advisories": "Advisory", "fare": "Fare (RM)", "units": "Units",
}


class ListingManager:
    """Responsibilities (CRC card, Section 4).

    - accepts a submission once it passes its own checks (PR2);
    - identifies the provider as new or existing by registration number;
    - keeps submissions Pending until a staff member decides;
    - on approval has the submission apply the changed fields to the listing;
    - on rejection records the reason;
    - records every decision in the audit log (S5) and emails the provider.
    """

    def __init__(self, data_store, audit_log, email_gateway, listing_store):
        """listing_store is the same object ListingCatalogue reads.

        It provides load_listings(). Listings are kept in memory in this
        prototype, so tourists see an approved change on their next search.
        """
        self._store = data_store
        self._audit = audit_log
        self._email = email_gateway
        self._listings = listing_store

    # ---------------------------------------------------------- submission
    def submit(self, registration_no: str, email: str, listing_id: str,
               raw_values: Dict[str, str]
               ) -> Tuple[Optional[ListingSubmission], Dict[str, str]]:
        """Check the form and, if valid, save a Pending submission.

        Returns (submission, {}) on success or (None, errors) where errors
        are keyed by form field so the page can show each next to its field.
        Nothing is shown to tourists until a staff member approves it.
        """
        errors: Dict[str, str] = {}
        listing = self._find_listing(listing_id)
        changes: Dict[str, object] = {}
        if listing is None:
            errors["listing_id"] = "Choose the listing you want to update."
        else:
            changes = self._changed_fields(listing, raw_values, errors)
            if not changes and not errors:
                errors["changes"] = ("Enter at least one new value that is "
                                     "different from the current details.")
        submission = ListingSubmission(
            registration_no, email, changes,
            listing_id=str(listing_id) if listing else "?")
        for field, message in submission.validate().items():
            if field == "changes":
                continue            # already reported above, more precisely
            errors[self._form_name(listing, field)] = message
        if errors:
            return None, errors

        provider = self._identify_provider(submission.registration_no,
                                           submission.provider_email)
        submission.link_provider(provider.entity_id)
        provider.add_submission(submission.entity_id)
        provider.add_listing(submission.listing_id)
        self._store.save_together([provider, submission])
        return submission, {}

    def get_submission(self, submission_id: str
                       ) -> Optional[ListingSubmission]:
        return self._store.load(ListingSubmission, submission_id)

    def pending_submissions(self) -> List[ListingSubmission]:
        """Pending submissions, oldest first, for the staff page."""
        found = self._store.find(ListingSubmission, lambda s: s.is_pending())
        return sorted(found, key=lambda s: (s.submitted_on, s.entity_id))

    def decided_submissions(self, limit: int = 10
                            ) -> List[ListingSubmission]:
        """Most recently decided submissions."""
        found = self._store.find(ListingSubmission,
                                 lambda s: not s.is_pending())
        found.sort(key=lambda s: s.decided_on or date.min, reverse=True)
        return found[:limit]

    # ----------------------------------------------------------- decisions
    def approve(self, submission_id: str, staff) -> ListingSubmission:
        """Approve a submission: apply its changes, audit and notify (4b)."""
        self._require_permission(staff)
        submission = self._load_pending(submission_id)
        listing = self._find_listing(submission.listing_id)
        if listing is None:
            raise LookupError("The listing for this submission no longer "
                              "exists or is not published.")
        before = {f: getattr(listing, f, None)
                  for f in submission.changed_fields}
        submission.approve(listing, staff.entity_id, date.today())
        provider = self._store.load(ServiceProvider, submission.provider_id)
        to_save = [submission]
        if provider is not None:
            provider.mark_verified()
            to_save.append(provider)
        self._store.save_together(to_save)
        self._audit.record(staff.entity_id, "Approved submission",
                           self._target(listing), before,
                           submission.changed_fields)
        self._notify(submission, "approved",
                     f"Your update to {self._name(listing)} has been "
                     "approved and is now shown to tourists.")
        return submission

    def reject(self, submission_id: str, staff,
               reason: str) -> ListingSubmission:
        """Reject a submission with a reason; the listing is unchanged (3a)."""
        self._require_permission(staff)
        submission = self._load_pending(submission_id)
        submission.reject(staff.entity_id, reason, date.today())
        self._store.save(submission)
        listing = self._find_listing(submission.listing_id)
        self._audit.record(staff.entity_id, "Rejected submission",
                           self._target(listing, submission.listing_id),
                           {}, {"reason": submission.rejection_reason})
        self._notify(submission, "rejected",
                     "Your update was not approved. Reason: "
                     f"{submission.rejection_reason}")
        return submission

    # ------------------------------------------------------------- helpers
    def editable_listings(self) -> list:
        """Published listings a provider can choose on the form."""
        return [listing for listing in self._catalogue_listings()
                if listing.category in EDITABLE_FIELDS]

    def listing_name(self, listing_id) -> str:
        listing = self._find_listing(listing_id)
        return self._name(listing) if listing else f"Listing {listing_id}"

    def current_value(self, listing_id, field: str):
        listing = self._find_listing(listing_id)
        return getattr(listing, field, None) if listing else None

    def _changed_fields(self, listing, raw_values: Dict[str, str],
                        errors: Dict[str, str]) -> Dict[str, object]:
        allowed = EDITABLE_FIELDS.get(listing.category, {})
        changes: Dict[str, object] = {}
        for form_field in FORM_FIELDS:
            raw = (raw_values.get(form_field) or "").strip()
            if not raw:
                continue                    # blank means "keep as it is"
            if form_field not in allowed:
                errors[form_field] = (
                    f"{FIELD_LABELS[form_field]} does not apply to "
                    f"{listing.category.value} listings.")
                continue
            value = self._parse(form_field, raw, errors)
            if form_field in errors:
                continue
            attribute = allowed[form_field]
            if value != getattr(listing, attribute, None):
                changes[attribute] = value
        return changes

    @staticmethod
    def _parse(form_field: str, raw: str, errors: Dict[str, str]):
        if form_field == "fare":
            try:
                return round(float(raw), 2)
            except ValueError:
                errors[form_field] = "Fare must be a number, e.g. 25.00."
                return None
        if form_field == "units":
            if not raw.isdigit():
                errors[form_field] = "Units must be a whole number, e.g. 12."
                return None
            return int(raw)
        return raw

    def _identify_provider(self, registration_no: str,
                           email: str) -> ServiceProvider:
        """Find the provider by registration number or record a new one."""
        found = self._store.find(
            ServiceProvider, lambda p: p.has_registration_no(registration_no))
        if found:
            provider = found[0]
            provider.update_contact_email(email)
            return provider
        return ServiceProvider(registration_no, email)

    def _require_permission(self, staff) -> None:
        if staff is None or not staff.is_allowed(
                StaffFunction.APPROVE_SUBMISSIONS):
            role = getattr(getattr(staff, "role", None), "value", "unknown")
            raise PermissionError(
                f"The {role} role is not allowed to approve submissions.")

    def _load_pending(self, submission_id: str) -> ListingSubmission:
        submission = self.get_submission(submission_id)
        if submission is None:
            raise LookupError(f"Submission {submission_id} was not found.")
        return submission

    def _notify(self, submission: ListingSubmission, outcome: str,
                body: str) -> None:
        self._email.send(submission.provider_email, "en",
                         f"Your listing update was {outcome}", body)

    def _catalogue_listings(self) -> list:
        listings = []
        seen = set()
        for listing in self._listings.load_listings():
            if listing.is_visible() and listing.listing_id not in seen:
                seen.add(listing.listing_id)
                listings.append(listing)
        return listings

    def _find_listing(self, listing_id):
        if listing_id in (None, "", "?"):
            return None
        for listing in self._catalogue_listings():
            if str(listing.listing_id) == str(listing_id):
                return listing
        return None

    @staticmethod
    def _form_name(listing, field: str) -> str:
        """Map a Listing attribute back to its form field for messages."""
        if listing is not None:
            for form_field, attribute in EDITABLE_FIELDS.get(
                    listing.category, {}).items():
                if attribute == field:
                    return form_field
        return field

    @staticmethod
    def _name(listing) -> str:
        return listing.names.get("en", "") if listing else ""

    @staticmethod
    def _target(listing, fallback=None) -> str:
        if listing is None:
            return f"Listing {fallback}"
        return f"Listing {listing.listing_id} ({listing.names.get('en', '')})"
