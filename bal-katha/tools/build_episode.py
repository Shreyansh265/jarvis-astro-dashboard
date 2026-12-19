"""Check an episode and build its readable script and copy-and-paste studio page.

Usage: python tools/build_episode.py 1
Writes script.md and studio.html beside episode.json. It never uploads anything.
"""
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_SECONDS = 15 * 60
WORDS_PER_SECOND = 2.3  # about 138 words a minute, the fastest we allow for this age
CLIP_SECONDS = 8
STYLE = "[[STYLE]]"  # the studio page swaps in the art style picked there
KINDS = {"Scripture", "Tradition", "Creative"}


def load(number):
    series = json.loads((ROOT / "series.json").read_text(encoding="utf-8"))
    folder = ROOT / "episodes" / f"ep{number:03d}"
    return series, json.loads((folder / "episode.json").read_text(encoding="utf-8")), folder


def words(shot):
    return sum(len(re.findall(r"[\w'’-]+", text)) for _, text in shot["lines"])


def check(series, ep):
    errors = []
    total = sum(s["sec"] for s in ep["shots"])
    if total > MAX_SECONDS:
        errors.append(f"Episode is {total}s, over the 15 minute limit")
    for i, s in enumerate(ep["shots"], 1):
        need = words(s) / WORDS_PER_SECOND
        if need > s["sec"]:
            errors.append(f"Shot {i}: {words(s)} words need {need:.0f}s but it has {s['sec']}s")
        if s["place"] not in series["places"]:
            errors.append(f"Shot {i}: unknown place {s['place']}")
        errors += [f"Shot {i}: unknown character {c}" for c in s["cast"] if c not in series["characters"]]
    if not ep["sources"]:
        errors.append("No sources listed")
    errors += [f"Source type must be one of {sorted(KINDS)}: {k}" for _, k, _ in ep["sources"] if k not in KINDS]
    return errors


def clock(sec):
    return f"{sec // 60}:{sec % 60:02d}"


def expand(series, ep):
    start, out = 0, []
    for i, s in enumerate(ep["shots"], 1):
        cast = "; ".join(series["characters"][c] for c in s["cast"])
        image = f"{s['action']} Setting: {series['places'][s['place']]}."
        if cast:
            image += f" Characters: {cast}."
        out.append({
            "n": i, "part": s["part"], "time": f"{clock(start)} to {clock(start + s['sec'])}",
            "sec": s["sec"], "clips": math.ceil(s["sec"] / CLIP_SECONDS), "action": s["action"],
            "lines": s["lines"], "sound": s["sound"], "image": f"{STYLE} Scene: {image}",
            "solo": f"{STYLE} An {CLIP_SECONDS} second animated cartoon clip. Scene: {image} Movement: {series['motion_rule']} No spoken words.",
            "video": f"{s['action']} {series['motion_rule']} Keep every character and the setting exactly as in the starting image. No spoken words.",
        })
        start += s["sec"]
    return out


def markdown(ep, shots):
    out = [f"# Episode {ep['number']}: {ep['title']}", "", ep["logline"], "",
           f"**Learning:** {ep['learning']}", "", f"**Word of the day:** {ep['word_of_the_day']}", ""]
    part = None
    for s in shots:
        if s["part"] != part:
            part = s["part"]
            out += [f"## {part}", ""]
        out += [f"**Shot {s['n']}, {s['time']}.** *{s['action']}*", ""]
        out += [f"- **{who}:** {text}" for who, text in s["lines"]]
        out += [f"- *Sound: {s['sound']}*", ""]
    out += ["## What comes from where", "", "| In the episode | Type | Source |", "|---|---|---|"]
    out += [f"| {a} | {b} | {c} |" for a, b, c in ep["sources"]]
    out += ["", "## What we simplified for children", ""] + [f"- {x}" for x in ep["simplified"]]
    return "\n".join(out) + "\n"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    number = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    series, ep, folder = load(number)
    errors = check(series, ep)
    if errors:
        print("\n".join(errors))
        return 1
    shots = expand(series, ep)
    total = sum(s["sec"] for s in shots)
    (folder / "script.md").write_text(markdown(ep, shots), encoding="utf-8")
    cast = [{"name": k.replace("_", " ").title(),
             "prompt": f"Character reference sheet, front, side and three-quarter view, plain cream background. {v}. {STYLE}"}
            for k, v in series["characters"].items()]
    data = {"ep": {k: ep[k] for k in ep if k != "shots"}, "shots": shots, "cast": cast, "styles": series["styles"],
            "style": series["default_style"], "length": clock(total)}
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    page = (ROOT / "tools" / "studio_template.html").read_text(encoding="utf-8")
    (folder / "studio.html").write_text(
        page.replace("__DATA__", payload).replace("__NUMBER__", str(number)), encoding="utf-8")
    print(f"OK: {len(shots)} shots, {clock(total)}, {sum(words(s) for s in ep['shots'])} spoken words, "
          f"{sum(s['clips'] for s in shots)} clips of {CLIP_SECONDS}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
