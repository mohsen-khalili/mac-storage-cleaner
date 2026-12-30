<img src="docs/icon.png" width="96" alt="">

# Mac Storage Cleaner

**The developer-friendly way to free up disk space**

See what fills your Mac, get suggestions with a reason for each one, and clean up without deleting anything. It is made with developers in mind and useful to everyone.

![The Smart tab, with layers for each suggestion on the left and the reasons on the right](docs/smart.png)

*All pictures here show made-up files.*

- **It knows developer leftovers.** Old `node_modules`, Docker images, Android SDK versions, Xcode builds and [much more](#what-it-knows-about-developer-tools).
- **Nothing is deleted for good.** Things you choose go to the Trash, so you can put them back. Photos in iCloud go to Recently Deleted in Photos.
- **You see it first.** Every suggestion has a preview that changes nothing, and you confirm the full list before a move.
- **It stays on your Mac.** The app sends nothing to the internet. It has no account and no tracking.
- **It is free and open source.** It covers the disk space part of what paid Mac cleaners do: a map of your disk, caches, leftovers, copies, big files and unused apps. It doesn't scan for malware or tune your Mac.

## What it knows about developer tools

Developer tools leave a lot behind, in places that are hard to find and hard to judge. Mac Storage Cleaner looks at your projects and tools to tell what is still in use.

### What it can move to the Trash for you

| You work with | It finds |
|---|---|
| Front end and Node | `node_modules`, `.next`, `.nuxt`, `.angular`, `.turbo` and `.parcel-cache`, `dist` and `build`†, old Node versions from nvm |
| Android | SDK platforms, system images, build tools, NDK, CMake and sources that no project or emulator needs, and emulators you don't start |
| iOS and Mac | Xcode's DerivedData, device support files and archives, simulator caches, `Pods` |
| Java and Kotlin | Gradle caches and old Gradle versions, the Maven library folder, `target`†, old Java builds |
| Python | Virtual environments in projects, pip's cache |
| Flutter, Rust, .NET, Go, PHP | `.dart_tool`, `target`†, `bin` and `obj`†, `vendor`† |
| JetBrains IDEs and Android Studio | Caches, settings and logs of versions you have replaced |
| VS Code and Cursor | Caches, old copies of extensions, and VS Code's saved state of your projects |
| Test tools | What Playwright, Cypress and others keep in `~/Library/Caches` |
| Virtual machines | Parallels, VMware Fusion and UTM machines you don't start |

† People also use these names for their own files, so git must confirm that the folder is ignored and holds no tracked file.

![Forgotten projects, each with the folders a tool can make again](docs/smart-projects.png)

For Android, it reads the build files of your projects and the settings of your emulators, so it can say why a version is no longer needed.

![Android SDK versions, each with the reason nothing uses it](docs/smart-android.png)

### What it shows you the command for

These tools keep their own records, so moving their files by hand would break them. The app shows how much they hold and the tool's own clean-up command, with a Copy button. It never runs the command.

| Tool | What you see |
|---|---|
| Docker | Four separate steps: unused images, stopped containers, unused volumes and build cache. The preview marks each one as staying or going |
| Homebrew | What `brew cleanup` would remove |
| npm, Yarn, pnpm, NuGet | The size and contents of the cache |
| iOS simulators | The ones your Xcode can't run any more |
| Ollama, Minikube | Your models and your clusters |
| Time Machine | How many snapshots are on this disk |

It looks for projects up to six folders deep in the usual places, such as `Projects`, `Developer`, `github`, `src`, `repos`, `work`, `IdeaProjects`, `AndroidStudioProjects`, `Documents` and `Desktop`.

## Install

### The app

1. Open [Releases](https://github.com/mohsen-khalili/mac-storage-cleaner/releases) and download `Mac-Storage-Cleaner-arm64.zip` for Apple silicon (M1 and later) or `Mac-Storage-Cleaner-x86_64.zip` for Intel. It needs macOS 13 or later.
2. Double-click the zip file, open the folder it makes and move **Mac Storage Cleaner** to your Applications folder.
3. Open it. macOS blocks it the first time, because the app isn't registered with Apple.
4. Go to **System Settings > Privacy & Security**, scroll down to **Security** and click **Open Anyway**. The button is there for about an hour after you try to open the app.

If you would rather not allow that, read the code and use the Terminal version instead. It does the same.

### From Terminal

```
git clone https://github.com/mohsen-khalili/mac-storage-cleaner.git
cd mac-storage-cleaner
python3 -m mac_storage_cleaner
```

Your browser opens with the app. Press Ctrl+C in Terminal to quit.

You need Python 3.9 or later. If your Mac doesn't have `git` or `python3` yet, macOS offers to install Apple's command line developer tools, which include both.

### Try it on made-up files

```
python3 -m mac_storage_cleaner --demo
```

This builds a small pretend home folder and its own Trash, so you can click everything.

## Permissions macOS may ask for

| macOS asks | Why |
|---|---|
| Access to Desktop, Documents and Downloads | To measure them and find copies and old installers |
| Control of Finder | To move what you chose to the Trash. Asked on your first move |
| Control of Photos | To open an item there when you click Show in Photos |
| Access to Photos | To show what takes space in your library, and to delete an item from iCloud when you click Delete |
| Full Disk Access (optional, you turn it on yourself) | Some folders in Library, such as Mail and device backups, show as 0 without it. The Photos and videos tab may need it too. It is in System Settings > Privacy & Security |

With the Terminal version, these permissions go to Terminal. Other apps with a terminal inside, such as Visual Studio Code, may not be allowed to ask for photos, and then Delete doesn't work there.

## What each tab does

**Explore** is a map of your home folder. Bigger blocks take more space. Click one to go inside. Well-known folders, such as Application Support, come with a line about what they are.

![Explore, with a block for each folder](docs/explore.png)

**Smart** looks for things you probably don't need and tells you why. It sorts them into *Safe bets*, *Take a look* and *Your call*. Nothing is ticked for you. The first picture on this page shows it.

**Junk** lists the usual places for leftovers. **SAFE** means apps make it again on their own. **REVIEW** means look first.

![Junk, with the four Docker steps at the top](docs/junk.png)

**Apps** shows each app's size and when you last opened it.

![Apps, with the ones not opened for a year in red](docs/apps.png)

**Big files** lists every file over 500 MB.

![Big files, with the ones not used for six months in red](docs/big-files.png)

Before anything moves, you see the full list once more:

![The last look before a move, with every item and its size](docs/review.png)

**Photos and videos** has two parts:

- *Files on this Mac* lists the photos and videos in your folders, biggest first, with a picture of each. Tick the ones you don't want and move them to the Trash.
- *In the Photos app* shows what fills your Photos library: big videos and photos, screen recordings, old screenshots, and what you deleted but still takes space. It also lists the biggest ones that only iCloud has, with their size there. **Show in Photos** opens an item there, so you can delete it. What only iCloud has also gets a **Delete** button: macOS asks you to confirm, and the item goes to Recently Deleted.

The app never touches the files in a Photos library, because moving them by hand breaks it. Photos does the deleting. It reads the list of photos from a temporary copy, and doesn't show names from your Hidden album.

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
- Some folders are off limits, whatever happens: `.ssh`, Keychains, Mail, Messages, Safari, Photos libraries, cloud drives, and your main folders themselves, such as Documents and Library.
- It doesn't follow links, and it doesn't touch other disks.
- Docker, Homebrew, simulators and similar tools keep their own records, so the app shows you their command and never runs it. **Those commands delete for good.** They don't use the Trash.
- Only your Mac can reach the page, and only with a secret that is new each time the app starts.

## Good to know

- Space comes free only when you **empty the Trash**.
- Finder copies on the same disk can share their space, so removing one may free less than its size.
- If Desktop and Documents are in iCloud, a file you remove there also goes from your other devices.
- The first look at a big folder can take a few minutes.
- To uninstall, move the app or the folder to the Trash. It keeps no settings and no history.

If Mac Storage Cleaner helped you, you can [buy me a coffee](https://buymeacoffee.com/m.khalili).

## Work on the code

```
python3 -m unittest                 # tests, on made-up files
python3 -m mac_storage_cleaner --demo       # look around
./packaging/build.sh                # build the Mac app, on a Mac
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for where things are. If you find a way to make the app move something it shouldn't, see [SECURITY.md](SECURITY.md).

## Licence

Copyright © 2026 Mohsen Khalili.

Mac Storage Cleaner is free software under the [GNU General Public License, version 3](LICENSE) (GPL-3.0-only). You may use, study, share and change it. If you pass on a copy or a changed version, it has to stay under the same licence, with its source code.

It comes without any warranty, so keep a backup, as you should anyway.

The Mac app also carries Python, pywebview and a few smaller libraries. Their licences are in `Third-party notices.txt`, next to the app in the zip file. The Terminal version needs only Python.

Mac is a trademark of Apple Inc. This project is not affiliated with Apple.
