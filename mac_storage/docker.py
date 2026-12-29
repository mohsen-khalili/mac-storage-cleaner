"""Docker, one kind of thing at a time. Only looks: the person runs the clean-up commands."""
import json
import os

from . import shell
from .config import cfg
from .measure import human, size_kb

STEPS = [
    ("images", "Docker ① unused images", "docker image prune -a", "REVIEW",
     "Images that no container uses. Docker can download public ones again. Ones you built, you build again."),
    ("containers", "Docker ② stopped containers", "docker container prune", "REVIEW",
     "Files saved only inside a stopped container go with it."),
    ("volumes", "Docker ③ unused volumes", "docker volume prune -a", "REVIEW",
     "Volumes can hold databases. What is in a removed volume is gone for good."),
    ("cache", "Docker ④ build cache (optional)", "docker builder prune -a", "SAFE",
     "Leftover build steps. The next build is slower, once."),
]
KIND_NAMES = {"images": "Images", "containers": "Containers", "volumes": "Local Volumes", "cache": "Build Cache"}


def data_folder():
    return os.path.join(cfg.lib, "Containers", "com.docker.docker", "Data")


def is_running():
    return shell.run(["docker", "info", "--format", "{{.ServerVersion}}"], timeout=20).ok


def json_lines(args):
    rows = []
    r = shell.run(args)
    for line in r.out.splitlines() if r.ok else []:
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    return rows


def parse_size(text):
    """'1.2GB (40%)' -> KB. Docker counts in thousands."""
    text = (text or "").split(" ")[0].strip()
    for unit, factor in (("TB", 1e12), ("GB", 1e9), ("MB", 1e6), ("kB", 1e3), ("KB", 1e3), ("B", 1)):
        if text.endswith(unit):
            try:
                return int(float(text[:-len(unit)]) * factor / 1024)
            except ValueError:
                return 0
    return 0


def freeable():
    """{"images": kb, ...}: what Docker itself says each step can free."""
    by_type = {row.get("Type"): parse_size(row.get("Reclaimable")) for row in
               json_lines(["docker", "system", "df", "--format", "{{json .}}"])}
    return {key: by_type.get(name, 0) for key, name in KIND_NAMES.items()}


def rows():
    """The Docker lines of the Junk tab, always together and in this order."""
    if not os.path.isdir(data_folder()):
        return []
    if not is_running():
        kb = size_kb(data_folder())
        return [{"label": "Docker", "path": data_folder(), "kb": kb, "safety": "REVIEW", "group": "docker",
                 "note": "Start Docker Desktop and scan again to see images, containers and volumes one by one."}] if kb else []
    free = freeable()
    return [{"label": label, "path": None, "kb": free[key], "safety": safety, "cmd": cmd, "note": note,
             "group": "docker", "preview": "docker-" + key} for key, label, cmd, safety, note in STEPS]


def preview(kind):
    if not is_running():
        return {"summary": "Docker isn't running. Start Docker Desktop, then open the preview again.", "sections": []}
    lines = {"images": _images, "containers": _containers, "volumes": _volumes, "cache": _cache}[kind]()
    step = next(s for s in STEPS if s[0] == kind)
    going = sum(1 for line in lines if line[3])
    return {"summary": f"{going} of {len(lines)} would be removed by “{step[2]}”. {step[4]}",
            "sections": [{"title": KIND_NAMES[kind], "rows": lines}]}


def _verdict(name, size, goes, stays_because=""):
    return [name, size, "will be removed" if goes else f"stays: {stays_because}", goes]


def _images():
    ids = shell.run(["docker", "ps", "-aq", "--no-trunc"])
    used = set()
    if ids.ok and ids.out:
        used = set(shell.run(["docker", "inspect", "--format", "{{.Image}}"] + ids.out.split()).out.split())
    return [_verdict(f"{i.get('Repository')}:{i.get('Tag')}", i.get("Size", ""), i.get("ID") not in used, "a container uses it")
            for i in json_lines(["docker", "image", "ls", "--no-trunc", "--format", "{{json .}}"])]


def _containers():
    out = []
    for c in json_lines(["docker", "ps", "-a", "--size", "--format", "{{json .}}"]):
        stopped = c.get("State") in ("exited", "created", "dead")
        out.append(_verdict(f"{c.get('Names')} ({c.get('Image')}), {c.get('Status')}", c.get("Size", "").split(" (")[0],
                            stopped, c.get("State") or "running"))
    return out


def _volumes():
    unused = set(shell.run(["docker", "volume", "ls", "-q", "--filter", "dangling=true"]).out.split())
    size = {}
    for whole in json_lines(["docker", "system", "df", "-v", "--format", "{{json .}}"]):
        size.update({v.get("Name"): v.get("Size", "") for v in whole.get("Volumes") or []})
    return [_verdict(v.get("Name"), size.get(v.get("Name"), ""), v.get("Name") in unused, "a container uses it")
            for v in json_lines(["docker", "volume", "ls", "--format", "{{json .}}"])]


def _cache():
    return [_verdict("All build cache", human(freeable()["cache"]), True)]
