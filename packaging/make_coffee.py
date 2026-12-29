"""Turns the "buy me a coffee" page on or off, everywhere at once.

    python3 packaging/make_coffee.py --coin USDT --network "BNB Smart Chain (BEP20)" --address <your public address>
    python3 packaging/make_coffee.py --off

It writes the page inside the app, the page on GitHub, the Sponsor button and the line in the README.
Until it runs, none of them exist and the app shows no link. Needs segno (pip install segno), which draws
the QR code on this computer. Only ever give it a public address, never a private key or recovery phrase.
"""
import argparse
import html
import os
import re
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(ROOT, "packaging", "coffee")
IN_APP = os.path.join(ROOT, "mac_storage_cleaner", "web", "coffee")
ON_GITHUB = os.path.join(ROOT, "docs", "coffee.md")
QR_ON_GITHUB = os.path.join(ROOT, "docs", "coffee-qr.svg")
FUNDING = os.path.join(ROOT, ".github", "FUNDING.yml")
LINK = "https://github.com/mohsen-khalili/mac-storage-cleaner/blob/main/docs/coffee.md"
START, END = "<!-- coffee -->", "<!-- /coffee -->"
LINE = "If Mac Storage Cleaner helped you, you can [buy me a coffee](docs/coffee.md)."

GITHUB_PAGE = """# Buy me a coffee

If Mac Storage Cleaner helped you, you can chip in the price of a coffee. It goes straight to my own wallet, with no site in between.

```
{address}
```

<img src="coffee-qr.svg" width="220" alt="QR code of the address">

**Send only {coin}, and only on {network}.** Money sent as another coin or on another network may be lost, and a transfer can't be undone.
"""


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def set_readme_line(line):
    path = os.path.join(ROOT, "README.md")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    new, found = re.subn(re.escape(START) + ".*?" + re.escape(END), lambda m: f"{START}{line}{END}", text, flags=re.S)
    if found != 1:
        raise SystemExit(f"README.md should have {START}{END} exactly once.")
    write(path, new)


def off():
    shutil.rmtree(IN_APP, ignore_errors=True)
    for path in (ON_GITHUB, QR_ON_GITHUB, FUNDING):
        if os.path.exists(path):
            os.remove(path)
    set_readme_line("")


def on(coin, network, address):
    import segno
    if not re.fullmatch(r"[A-Za-z0-9_:-]{20,120}", address):
        raise SystemExit("That doesn't look like a public address. A recovery phrase or key must never go here.")
    off()
    shutil.copytree(TEMPLATE, IN_APP)
    with open(os.path.join(TEMPLATE, "index.html"), encoding="utf-8") as f:
        page = f.read()
    for key, value in (("COIN", coin), ("NETWORK", network), ("ADDRESS", address)):
        page = page.replace("{{" + key + "}}", html.escape(value))
    write(os.path.join(IN_APP, "index.html"), page)
    code = segno.make(address, error="m", micro=False)
    for path in (os.path.join(IN_APP, "qr.svg"), QR_ON_GITHUB):
        code.save(path, scale=8, border=4, light="#fff", dark="#17211f")
    write(ON_GITHUB, GITHUB_PAGE.format(coin=coin, network=network, address=address))
    write(FUNDING, f'custom: ["{LINK}"]\n')
    set_readme_line(f"\n{LINE}\n")
    print(f"On, for {coin} on {network}:\n{address}\nCompare it with your wallet, letter by letter, and scan the QR code once.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Turn the coffee page on or off")
    parser.add_argument("--coin")
    parser.add_argument("--network")
    parser.add_argument("--address")
    parser.add_argument("--off", action="store_true")
    o = parser.parse_args()
    if o.off:
        off()
    elif o.coin and o.network and o.address:
        on(o.coin.strip(), o.network.strip(), o.address.strip())
    else:
        parser.error("give --coin, --network and --address, or --off")
