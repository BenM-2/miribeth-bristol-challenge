"""``python -m flaskapp`` starts the development server."""

from . import create_app

if __name__ == "__main__":
    create_app().run(debug=True)
