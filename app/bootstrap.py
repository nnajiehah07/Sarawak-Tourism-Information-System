"""SystemBootstrapper: creates every shared object once, in dependency order.

Follows Section 5.1 of the report. Each owner adds their own lines where the
TODO comments are. Only this class creates managers and gateways; portals
receive them already built (Dependency Injection).
"""
from dataclasses import dataclass, field
from typing import Optional

from app.config import AppConfig, load_config
from app.infrastructure.data_store import DataStore
from app.infrastructure.gateways import (
    EmailGateway, IdentityGateway, PaymentGateway, ReservationGateway,
    SimulatedEmailGateway, SimulatedIdentityGateway,
    SimulatedPaymentGateway, SimulatedReservationGateway,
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
    audit_log: Optional[object] = None          # Chang Yee
    activity_log: Optional[object] = None       # Chang Yee
    catalogue: Optional[object] = None          # Nicholina
    listing_manager: Optional[object] = None    # Chang Yee
    review_manager: Optional[object] = None     # Muzamil
    booking_manager: Optional[object] = None    # Ji Yan
    payment_manager: Optional[object] = None    # Ji Yan
    report_generator: Optional[object] = None   # Chang Yee
    extras: dict = field(default_factory=dict)  # spare slot for anything else


class SystemBootstrapper:
    """Composition root of the system."""

    def __init__(self, config: Optional[AppConfig] = None):
        self._config = config or load_config()          # Stage 1: configuration

    def start(self) -> AppContext:
        """Build all objects and return the context used by the portals."""
        ctx = self.build_infrastructure()               # Stage 2
        self.build_logging(ctx)                         # Stage 3
        self.build_catalogue(ctx)                       # Stage 4
        self.build_services(ctx)                        # Stage 5
        self.register_timers(ctx)                       # Stage 6
        self.seed_demo_data(ctx)                        # Stage 7
        return ctx

    def build_infrastructure(self) -> AppContext:
        """Stage 2: one DataStore and one (simulated) gateway of each kind."""
        return AppContext(
            config=self._config,
            data_store=DataStore(self._config.db_path),
            payment_gateway=SimulatedPaymentGateway(self._config.payment_secret),
            reservation_gateway=SimulatedReservationGateway(),
            email_gateway=SimulatedEmailGateway(),
            identity_gateway=SimulatedIdentityGateway(),
        )

    def build_logging(self, ctx: AppContext) -> None:
        """Stage 3. TODO (Chang Yee): ctx.audit_log = AuditLog(ctx.data_store); ctx.activity_log = ActivityLog(ctx.data_store)"""

    def build_catalogue(self, ctx: AppContext) -> None:
        """Stage 4. TODO (Nicholina): ctx.catalogue = ListingCatalogue(ctx.data_store, ctx.activity_log)"""

    def build_services(self, ctx: AppContext) -> None:
        """Stage 5, in this order.

        TODO (Chang Yee): ctx.listing_manager = ListingManager(ctx.data_store, ctx.audit_log, ctx.email_gateway)
        TODO (Muzamil):   ctx.review_manager = ReviewManager(ctx.data_store, ctx.audit_log, ctx.email_gateway)
        TODO (Ji Yan):    ctx.booking_manager = BookingManager(ctx.reservation_gateway, ctx.catalogue,
                                                               ctx.data_store, ctx.config.hold_minutes)
        TODO (Ji Yan):    ctx.payment_manager = PaymentManager(ctx.payment_gateway, ctx.booking_manager,
                                                               ctx.data_store, ctx.email_gateway)
        TODO (Chang Yee): ctx.report_generator = ReportGenerator(ctx.activity_log, ctx.data_store, ctx.email_gateway)
        """

    def register_timers(self, ctx: AppContext) -> None:
        """Stage 6 (C8). TODO (Ji Yan, Chang Yee): run booking_manager.release_expired_holds every minute
        and report_generator.send_monthly_report at 03:00 on the first day of each month."""

    def seed_demo_data(self, ctx: AppContext) -> None:
        """Stage 7 (prototype only). TODO (all): add your sample listings, provider, tourist and staff here."""
