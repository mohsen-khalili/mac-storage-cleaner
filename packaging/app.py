"""The Mac app: the same page in a window of its own. Closing the window quits the app."""
import sys
import urllib.request

from mac_storage_cleaner.server import Server


def check(server):
    """--check: proves that the built app can start and find its own files, without opening a window."""
    page = server.url.split("#")[0]
    for name in ("", "app.js", "style.css"):
        assert urllib.request.urlopen(page + name, timeout=10).read()
    for name, words in (("licence.txt", "GNU GENERAL PUBLIC LICENSE"), ("notices.txt", "pywebview")):
        assert words in urllib.request.urlopen(page + name, timeout=10).read().decode()
    print("The licence and the notices are in the app.")
    import webview  # noqa: F401
    print("The app starts and finds its files.")


def main():
    if "--delete-photo" in sys.argv:  # the app starts itself like this: see photos.delete
        from mac_storage_cleaner import photokit
        return photokit.main(sys.argv)
    if "--demo" in sys.argv:
        from mac_storage_cleaner import demo
        demo.use()
    server = Server().in_background()
    if "--check" in sys.argv:
        return check(server)
    import webview
    webview.create_window("Mac Storage Cleaner", server.url, width=1200, height=820, min_size=(720, 520), text_select=True)
    webview.start()


if __name__ == "__main__":
    main()
