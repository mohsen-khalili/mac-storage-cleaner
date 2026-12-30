"""Plain words for folders people meet in Explore and wonder about."""
from .config import cfg

ABOUT = {
    "Library": "Where apps keep their settings, data and caches. macOS hides it, because apps break if their files go missing.",
    "Library/Application Support": "Where apps keep the data they need to work, such as profiles, databases and downloads. "
                                   "Free space from inside the app itself where you can.",
    "Library/Application Support/Google": "Mostly Chrome: a folder for each profile, with its history, extensions and offline site data, "
                                          "and sometimes an AI model that Chrome downloads. Clear it from Chrome's own settings.",
    "Library/Application Support/Google/Chrome": "One folder per Chrome profile (Default, Profile 1 and so on), plus files Chrome downloads for itself.",
    "Library/Application Support/Google/Chrome/OptGuideOnDeviceModel": "An AI model that Chrome runs on your Mac. Chrome downloads it by itself.",
    "Library/Application Support/MobileSync": "Backups of iPhones and iPads made on this Mac.",
    "Library/Caches": "Copies apps keep to run faster. They make them again when needed.",
    "Library/Containers": "The private folders of sandboxed apps. Each app's documents and settings live inside its own.",
    "Library/Group Containers": "Data shared between apps of one maker, such as Office or a chat app and its helper.",
    "Library/Containers/com.docker.docker": "Docker's virtual disk, with every image, container and volume. Clean it with Docker's own commands.",
    "Library/Developer": "Xcode's files: builds, simulators and device support.",
    "Library/Developer/CoreSimulator": "The iPhone and iPad simulators that Xcode runs.",
    "Library/Android": "The Android SDK that Android Studio downloads.",
    "Library/Mobile Documents": "iCloud Drive. What you remove here also goes from your other devices.",
    "Library/CloudStorage": "Google Drive, Dropbox, OneDrive and others. What you remove here also goes from the cloud.",
    "Library/Mail": "Every message and attachment Mail has downloaded.",
    "Library/Messages": "Your Messages history, with photos and videos people sent you.",
    "Library/Logs": "Diaries that apps write about their own work.",
    ".Trash": "What you threw away. It takes space until you empty the Trash.",
    ".gradle": "Android and Java build tool: downloaded libraries and copies of Gradle itself.",
    ".m2": "Libraries that Maven downloaded for Java projects.",
    ".npm": "Packages npm downloaded for JavaScript projects.",
    ".android": "Android emulators and their virtual phones' storage.",
    ".ollama": "AI models that Ollama downloaded.",
    ".cache": "Downloads that command-line tools keep. AI tools often put models here.",
    ".docker": "Docker's settings and command-line plugins.",
    ".nvm": "Every version of Node you installed with nvm.",
    "Parallels": "Virtual machines. Each one is a whole computer with its own disk.",
}


PHOTOS = ("A Photos library, with your pictures and Photos' own records of them. Don't change anything in here by hand. "
          "The Photos and videos tab shows what takes the space and where in Photos to remove it.")


def about(path):
    if ".photoslibrary" in path.lower():
        return PHOTOS
    return ABOUT.get(path[len(cfg.home) + 1:]) if path.startswith(cfg.home + "/") else None
