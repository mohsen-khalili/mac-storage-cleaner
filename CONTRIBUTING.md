# Helping out

Bug reports and ideas are welcome as issues. Please don't send code for now: the project doesn't take outside code yet.

## Where things are

| File | What it does |
|---|---|
| `mac_storage_cleaner/trash.py` | Offers, the rules for what may move, and the move itself |
| `mac_storage_cleaner/smart.py` | The checks behind the Smart tab |
| `mac_storage_cleaner/junk.py` | The list of well-known places |
| `mac_storage_cleaner/projects.py`, `android.py`, `docker.py` | What each of them knows about its tool |
| `mac_storage_cleaner/media.py`, `photos.py` | Photos and videos in folders, and what is inside a Photos library, whose files the app never touches |
| `mac_storage_cleaner/photokit.py` | Asks macOS to delete one photo that only iCloud has |
| `mac_storage_cleaner/preview.py` | The dry run |
| `mac_storage_cleaner/measure.py`, `folders.py` | Sizes and dates, and the one-line explanations in Explore |
| `mac_storage_cleaner/server.py`, `web/` | The local server and the page |
| `mac_storage_cleaner/demo.py` | The made-up Mac for `--demo`, the tests and the pictures |
| `packaging/` | The Mac app, its icon, and the licences of what it carries |

## Rules that keep people's files safe

1. Nothing is deleted for good. Moves happen only in `trash.move`. The one exception is `photos.delete`, where macOS asks the person and Photos keeps the item in Recently Deleted.
2. The page sends ids, never paths.
3. When the app isn't sure, it says REVIEW or stays silent. A missed suggestion costs a little space. A wrong one costs trust.
4. Every suggestion says why, in words a person without a technical job understands.
5. If time can make a suggestion wrong, give it a `recheck`.
6. No packages at run time, and Python 3.9 must work.

## Add a check to the Smart tab

Write a function in `smart.py` that takes `ctx` and returns a list of `finding(...)`, and add it to `CHECKS`. Add an example to `demo.py` and a test that shows both what it suggests and what it leaves alone.

## Release

Change the version in `mac_storage_cleaner/__init__.py` and say what is new in `CHANGELOG.md`. Then open **Actions > Release > Run workflow** and tick the publish box. GitHub builds the app for both kinds of Mac and puts it on the Releases page.
