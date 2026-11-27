"""Start the web app: python -m labels_app [--host 0.0.0.0] [--port 8080] [--db path]"""
import argparse

from . import create_app


def main():
    p = argparse.ArgumentParser(description="Space Reference Labels web app")
    p.add_argument("--host", default="127.0.0.1", help="Use 0.0.0.0 to let other PCs on the network connect")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--db", default=None, help="Database file (default labels.db in the current folder)")
    a = p.parse_args()
    app = create_app(a.db)
    try:
        from waitress import serve
        print(f"Space Reference Labels running at http://{a.host}:{a.port}/")
        serve(app, host=a.host, port=a.port)
    except ImportError:
        app.run(host=a.host, port=a.port)


if __name__ == "__main__":
    main()
