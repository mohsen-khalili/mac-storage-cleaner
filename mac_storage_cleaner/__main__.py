"""python3 -m mac_storage_cleaner [--demo] [--no-browser]"""
import argparse
import sys
import webbrowser

from . import __version__
from .server import Server


def main():
    parser = argparse.ArgumentParser(prog="mac-storage-cleaner", description="See what fills your Mac, and clean it up without deleting anything.")
    parser.add_argument("--demo", action="store_true", help="try it on a made-up home folder; your own files are not read or moved")
    parser.add_argument("--no-browser", action="store_true", help="print the address instead of opening it")
    parser.add_argument("--version", action="version", version=f"Mac Storage Cleaner {__version__}")
    options = parser.parse_args()

    if options.demo:
        from . import demo
        demo.use()
        print("Demo: everything you see is made up.")
    elif sys.platform != "darwin":
        sys.exit("Mac Storage Cleaner works on macOS only. Try --demo to look around.")

    server = Server()
    print(f"Mac Storage Cleaner is open at {server.url}\nKeep this window open. Press Ctrl+C to quit.")
    if not options.no_browser:
        webbrowser.open(server.url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBye!")


if __name__ == "__main__":
    main()
