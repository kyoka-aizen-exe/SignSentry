import os

from waitress import serve

from app import create_app


application = create_app()

host = os.environ.get("SIGNSENTRY_HOST", "127.0.0.1")
port = int(os.environ.get("SIGNSENTRY_PORT", "5000"))
threads = int(os.environ.get("SIGNSENTRY_THREADS", "4"))


if __name__ == "__main__":
    # Waitress serves this private WSGI app over HTTP. Public deployments must
    # place it behind an HTTPS reverse proxy; never expose Waitress directly.
    serve(application, host=host, port=port, threads=threads, url_scheme="http")
