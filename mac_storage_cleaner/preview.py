"""The dry run: shows what would happen, and changes nothing."""
import os
import shlex

from . import docker, junk, shell, trash
from .config import cfg
from .measure import children, date, human, mtime, sizes

SHOWN = 80


def show(key):
    if key.startswith("docker-"):
        return docker.preview(key[len("docker-"):])
    tool = next((t for t in junk.TOOLS if key == "tool-" + t[0]), None)
    if tool:
        return of_tool(tool)
    o = trash.get(key)
    return of_offer(o) if o else {"summary": "This suggestion is no longer there. Scan again.", "sections": []}


def of_tool(tool):
    label, rel, _, note, cmd, look = tool
    sections = []
    if look:
        sections.append({"title": "What the tool says ($ " + shlex.join(look) + ")", "text": shell.run(look).out or "Nothing to remove."})
    sections.append(listing("What is in the folder now", children(cfg.path(rel))))
    return {"summary": f"{note} This app doesn't touch it. Run “{cmd}” in Terminal when you're ready.", "sections": sections}


def of_offer(o):
    problem = trash.problem_with(o)
    if problem:
        return {"summary": f"Nothing would move. {problem}", "sections": []}
    going, staying = [], []
    for t in o.targets():
        (staying if trash.why_not(t) else going).append(t)
    total = human(sum(sizes(going)))
    if o.mode == "contents":
        summary = f"{len(going)} item{'s' * (len(going) != 1)} inside this folder would move to the Trash, {total} in all. The folder itself stays."
        sections = [listing("Would move, biggest first", going, going=True)]
        if staying or o.keep:
            kept = [n for n in o.keep if os.path.lexists(os.path.join(o.path, n))]
            sections.append({"title": "Would stay", "rows": [[n, "", "holds more than cache", False] for n in sorted(kept)]
                             + [[os.path.basename(t), "", trash.why_not(t), False] for t in staying]})
    elif not going:
        return {"summary": f"Nothing would move. {trash.why_not(o.path)}", "sections": []}
    elif os.path.isdir(o.path):
        summary = f"This whole folder would move to the Trash, {total}."
        sections = [listing("What is in it, biggest first", children(o.path))]
    else:
        summary = f"This file would move to the Trash, {total}."
        sections = [listing("File", [o.path], going=True)]
    if len(o.targets()) > 1 and o.mode == "whole":
        summary += " Its settings file goes with it."
    if o.twin:
        sections.append({"title": "The copy that stays", "rows": [[cfg.short(o.twin), "", "stays", False]]})
    sections = [s for s in sections if s.get("rows") or "text" in s]
    return {"summary": summary + " You can put it back from the Trash.", "sections": sections + (o.about() if o.about else [])}


def listing(title, paths, going=None):
    ranked = sorted(zip(sizes(paths), paths), key=lambda x: -x[0])
    if len(ranked) > SHOWN:
        title += f" ({len(ranked) - SHOWN} smaller ones not shown)"
    return {"title": title, "rows": [[os.path.basename(p) + ("/" if os.path.isdir(p) else ""), human(kb), "changed " + date(mtime(p)), going]
                                     for kb, p in ranked[:SHOWN]]}
