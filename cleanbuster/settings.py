"""Small JSON settings file: folders the user asked Clean Buster to check."""
import json
import os


def _file():
    base = os.environ.get("CLEANBUSTER_CONFIG") or os.path.join(
        os.environ.get("APPDATA", os.path.expanduser("~")), "CleanBuster")
    return os.path.join(base, "settings.json")


def load():
    try:
        with open(_file(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(data):
    path = _file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".new"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def custom_folders():
    return [p for p in load().get("folders", []) if isinstance(p, str)]


def set_custom_folders(folders):
    data = load()
    data["folders"] = folders
    save(data)
