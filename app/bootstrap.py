"""SystemBootstrapper: creates every shared object once, in dependency order.

Follows Section 5.1 of the report. Each owner adds their own lines where the
TODO comments are. Only this class creates managers and gateways; portals
receive them already built (Dependency Injection).
"""

from dataclasses import dataclass, field
from typing import Optional

from app.config import AppConfig, load_config
from app.domain.staff_member import StaffMember, StaffRole
from app.infrastructure.activity_log import ActivityLog
from app.infrastructure.audit_log import AuditLog
from app.infrastructure.data_store import DataStore
from app.infrastructure.gateways import (
    EmailGateway,
    IdentityGateway,
    PaymentGateway,
    ReservationGateway,
    SimulatedEmailGateway,
    SimulatedIdentityGateway,
    SimulatedPaymentGateway,
    SimulatedReservationGateway,
)


@dataclass
class AppContext:
    """Everything the web layer needs. Owners add their objects as new fields."""

    config: AppConfig
    data_store: DataStore
    payment_gateway: PaymentGateway
    reservation_gateway: ReservationGateway
    email_gateway: EmailGateway
    identity_gateway: IdentityGateway
    # Added by owners (Stage 3-5):
    audit_log: Optional[object] = None  # Chang Yee
    activity_log: Optional[object] = None  # Chang Yee
    catalogue: Optional[object] = None  # Nicholina
    listing_manager: Optional[object] = None  # Chang Yee
    review_manager: Optional[object] = None  # Muzamil
    booking_manager: Optional[object] = None  # Ji Yan
    payment_manager: Optional[object] = None  # Ji Yan
    report_generator: Optional[object] = None  # Chang Yee
    extras: dict = field(default_factory=dict)  # spare slot for anything else


class SystemBootstrapper:
    """Composition root of the system."""

    def __init__(self, config: Optional[AppConfig] = None):
        self._config = config or load_config()  # Stage 1: configuration

    def start(self) -> AppContext:
        """Build all objects and return the context used by the portals."""
        ctx = self.build_infrastructure()  # Stage 2
        self.build_logging(ctx)  # Stage 3
        self.build_catalogue(ctx)  # Stage 4
        self.build_services(ctx)  # Stage 5
        self.seed_demo_data(ctx)  # Stage 6
        self.restore_reservations(ctx)  # Stage 7
        self.register_timers(ctx)  # Stage 8
        return ctx

    def build_infrastructure(self) -> AppContext:
        """Stage 2: one DataStore and one (simulated) gateway of each kind."""
        store = DataStore(self._config.db_path)
        return AppContext(
            config=self._config,
            data_store=store,
            payment_gateway=SimulatedPaymentGateway(self._config.payment_secret),
            reservation_gateway=SimulatedReservationGateway(
                default_price=360.0,
                data_store=store,
                hold_minutes=self._config.hold_minutes,
            ),
            email_gateway=SimulatedEmailGateway(),
            identity_gateway=SimulatedIdentityGateway(),
        )

    def build_logging(self, ctx: AppContext) -> None:
        """Stage 3 (Chang Yee): audit and activity logs on the shared DataStore."""
        ctx.audit_log = AuditLog(ctx.data_store)
        ctx.activity_log = ActivityLog(ctx.data_store)

    def build_catalogue(self, ctx: AppContext) -> None:
        """Stage 4: one shared listing store, read by the catalogue and changed
        by ListingManager. Listings are sample data held in memory until
        Listing can be saved through DataStore.
        """
        from app.services.listing_catalogue import ListingCatalogue
        from app.services.sample_listings import SampleStore

        ctx.extras["listing_store"] = SampleStore()
        ctx.catalogue = ListingCatalogue(ctx.extras["listing_store"], ctx.activity_log)

    def build_services(self, ctx: AppContext) -> None:
        """Stage 5: managers built on shared store, logs and gateways."""
        from app.services.booking_manager import BookingManager
        from app.services.payment_manager import PaymentManager
        from app.services.listing_manager import ListingManager
        from app.services.review_manager import ReviewManager

        ctx.listing_manager = ListingManager(
            ctx.data_store,
            ctx.audit_log,
            ctx.email_gateway,
            ctx.extras["listing_store"],
        )

        ctx.review_manager = ReviewManager(
            ctx.data_store,
            ctx.audit_log,
            ctx.email_gateway,
            ctx.extras["listing_store"],
        )

        ctx.booking_manager = BookingManager(
            ctx.reservation_gateway,
            ctx.catalogue,
            ctx.data_store,
            ctx.config.hold_minutes,
            ctx.email_gateway,
        )
        ctx.payment_manager = PaymentManager(
            ctx.payment_gateway, ctx.booking_manager, ctx.data_store, ctx.email_gateway
        )

    def restore_reservations(self, ctx: AppContext) -> None:
        """Recover legacy simulated holds and expire overdue bookings on startup."""
        from app.domain.booking import Booking

        for listing in ctx.extras["listing_store"].load_listings():
            ctx.booking_manager.configure_capacity(listing)
        for booking in ctx.data_store.find(Booking):
            listing = ctx.catalogue.get_listing(booking.listing_id)
            ref = getattr(listing, "reservation_ref", None)
            if ref:
                ctx.reservation_gateway.restore_booking(booking, ref)
        ctx.booking_manager.release_expired_holds()

    def register_timers(self, ctx: AppContext) -> None:
        """Register the expiry worker; the executable owns its lifecycle (C8)."""
        from app.infrastructure.hold_expiry_worker import HoldExpiryWorker

        ctx.extras["hold_expiry_worker"] = HoldExpiryWorker(
            ctx.booking_manager, ctx.config.hold_check_seconds
        )
        # Monthly reporting remains outside Scenario 2.

    def seed_demo_data(self, ctx: AppContext) -> None:
        """Stage 7 (prototype only). TODO (all): add your sample listings, provider, tourist and staff here."""
        self._seed_staff(ctx)
        # Deterministic Scenario 2 fixture for the simulated provider.
        ctx.reservation_gateway.blocked_dates_by_ref["R1"] = {"2026-12-12"}

    @staticmethod
    def _seed_staff(ctx: AppContext) -> None:
        """Demo staff accounts (Chang Yee). Created once; passwords are stored hashed."""
        demo = [
            (
                "S1",
                "Aisyah Rahman",
                "aisyah@stb.my",
                StaffRole.MANAGEMENT_TEAM,
                "Kuching2026",
                "123456",
            ),
            (
                "S2",
                "Daniel Tan",
                "daniel@stb.my",
                StaffRole.SYSTEM_ADMINISTRATOR,
                "Admin2026!",
                "654321",
            ),
        ]
        for user_id, name, email, role, password, code in demo:
            if ctx.data_store.load(StaffMember, user_id) is None:
                ctx.data_store.save(
                    StaffMember.create(user_id, name, email, role, password, code)
                )
