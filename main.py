"""Entry point. Run with:  set FLASK_APP=main  (Windows)  or  export FLASK_APP=main  (Mac/Linux), then  flask run"""
from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
