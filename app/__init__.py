"""Flask application factory. Builds the system through SystemBootstrapper."""

from flask import Flask, render_template

from app.bootstrap import SystemBootstrapper


def create_app() -> Flask:
    """Create the web app and register its public page routes."""
    bootstrapper = SystemBootstrapper()
    context = bootstrapper.start()

    app = Flask(__name__, template_folder="web/templates", static_folder="web/static")
    app.config["SECRET_KEY"] = context.config.secret_key
    app.extensions["tourism"] = context  # portals read the shared objects from here

    @app.route("/")
    def home():
        from app.services.search_options import CATEGORIES

        return render_template("home.html", categories=CATEGORIES)

    # TODO (owners): register your routes or blueprints here, for example
    #   from app.web.search_routes import search_bp; app.register_blueprint(search_bp)

    from app.web.search_routes import search_bp

    app.register_blueprint(search_bp)

    # Search pages and ListingManager share the bootstrapped catalogue, so an
    # approved listing update is shown on the next search (Scenario 4).
    app.config["catalogue"] = context.catalogue

    from app.web.listing_admin_routes import listing_admin_bp

    app.register_blueprint(listing_admin_bp)

    from app.web.review_routes import review_bp

    app.register_blueprint(review_bp)

    from app.web.booking_routes import booking_bp

    app.register_blueprint(booking_bp)

    return app
