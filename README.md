<img src="docs/icon.png" width="96" alt="">

# Mac Storage

See what fills your Mac, get suggestions with a reason for each one, and clean up without deleting anything.

![The Smart tab, with layers for each suggestion on the left and the reasons on the right](docs/smart.png)

*All pictures here show made-up files.*

- **Nothing is deleted.** Things you choose go to the Trash, so you can put them back.
- **You see it first.** Every item has a preview that changes nothing, and you confirm the full list before a move.
- **It stays on your Mac.** The app sends nothing to the internet. It has no account and no tracking.
- **No extra packages.** The code is plain Python and a small web page.

## Install

### The app

1. Open [Releases](https://github.com/mohsen-khalili/mac-storage/releases) and download `Mac-Storage-arm64.zip` for Apple silicon (M1 and later) or `Mac-Storage-x86_64.zip` for Intel. It needs macOS 13 or later.
2. Double-click the zip file and move **Mac Storage** to your Applications folder.
3. Open it. macOS blocks it the first time, because the app isn't registered with Apple.
4. Go to **System Settings > Privacy & Security**, scroll down to **Security** and click **Open Anyway**. The button is there for about an hour after you try to open the app.

If you would rather not allow that, read the code and use the Terminal version instead. It does the same.

### From Terminal

```
git clone https://github.com/mohsen-khalili/mac-storage.git
cd mac-storage
python3 -m mac_storage
```

Your browser opens with the app. Press Ctrl+C in Terminal to quit.

You need Python 3.9 or later. If your Mac doesn't have `git` or `python3` yet, macOS offers to install Apple's command line developer tools, which include both.

### Try it on made-up files

```
python3 -m mac_storage --demo
```

This builds a small pretend home folder and its own Trash, so you can click everything.

## Permissions macOS may ask for

| macOS asks | Why |
|---|---|
| Access to Desktop, Documents and Downloads | To measure them and find copies and old installers |
| Control of Finder | To move what you chose to the Trash. Asked on your first move |
| Full Disk Access (optional, you turn it on yourself) | Some folders in Library, such as Mail and device backups, show as 0 without it. It is in System Settings > Privacy & Security |

With the Terminal version, these permissions go to Terminal.

## What each tab does

**Explore** is a map of your home folder. Bigger blocks take more space. Click one to go inside. Well-known folders, such as Application Support, come with a line about what they are.

**Smart** looks for things you probably don't need and tells you why. It sorts them into *Safe bets*, *Take a look* and *Your call*. Nothing is ticked for you.

**Junk** lists the usual places for leftovers. **SAFE** means apps make it again on their own. **REVIEW** means look first. Docker comes in four separate steps: unused images, stopped containers, unused volumes and build cache.

**Apps** shows each app's size and when you last opened it.

**Big files** lists every file over 500 MB.

![The last look before a move, with every item and its size](docs/review.png)

## How Smart decides

| Suggestion | When it appears |
|---|---|
| Forgotten projects | Nobody edited the project for 60 days. Only folders that tools can make again, such as `node_modules`. For names people also use, such as `build`, git must confirm that the folder is ignored and holds no tracked file |
| Installers for apps you have | The file name starts with the name of an app you have installed |
| Copies | Two files match byte for byte. One always stays |
| Android SDK versions | No project edited in the last 180 days needs it, no emulator started in the last 60 days uses it, nobody opened it for 90 days, and it isn't the newest |
| Old IDE, extension, Gradle, Node and Java versions | A newer version is installed |
| Data of removed apps | Spotlight finds no app with that name, and nothing changed in the folder for 30 days |
| Apps you don't open | macOS last saw it opened over a year ago, or has no record of it for an app that has been there for over a year |
| Big forgotten files | Over 300 MB and not opened for 180 days |

These are good guesses, not facts. Read the reason before you tick something.

## How it keeps your files safe

- Moves go through Finder, so **Put Back** works.
- The page can only choose from what the app itself suggested. It can't send the app a path.
- Right before a move, the app checks each item again. If a file changed, a project was edited or the other copy is gone, the item stays.
- Some folders are off limits, whatever happens: `.ssh`, Keychains, Mail, Messages, Safari, cloud drives, and your main folders themselves, such as Documents and Library.
- It doesn't follow links, and it doesn't touch other disks.
- Docker, Homebrew, simulators and similar tools keep their own records, so the app shows you their command and never runs it. **Those commands delete for good.** They don't use the Trash.
- Only your Mac can reach the page, and only with a secret that is new each time the app starts.

## Good to know

- Space comes free only when you **empty the Trash**.
- Finder copies on the same disk can share their space, so removing one may free less than its size.
- If Desktop and Documents are in iCloud, a file you remove there also goes from your other devices.
- The first look at a big folder can take a few minutes.
- To uninstall, move the app or the folder to the Trash. It keeps no settings and no history.

<!-- coffee -->
If Mac Storage helped you, you can [buy me a coffee](docs/coffee.md).
<!-- /coffee -->

## Work on the code

```
python3 -m unittest                 # tests, on made-up files
python3 -m mac_storage --demo       # look around
./packaging/build.sh                # build the Mac app, on a Mac
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for where things are. If you find a way to make the app move something it shouldn't, see [SECURITY.md](SECURITY.md).

## Licence

Not chosen yet. Until it is, all rights are reserved. The app comes without a warranty, so keep a backup, as you should anyway.
