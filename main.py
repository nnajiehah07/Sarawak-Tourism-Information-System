"""Entry point. Run with:  set FLASK_APP=main  (Windows)  or  export FLASK_APP=main  (Mac/Linux), then  flask run"""
from app import create_app

app = create_app()

if __name__ == "__main__":
    context = app.extensions["tourism"]
    worker = context.extras["hold_expiry_worker"]
    worker.start()
    try:
        # Disable the reloader so a second worker is not started.
        app.run(debug=True, use_reloader=False)
    finally:
        worker.stop()
        context.data_store.close()
