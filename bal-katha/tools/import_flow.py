"""File a Google Flow download into an episode.

python tools/import_flow.py 1 "C:/Users/you/Downloads/bundle.zip"   (a zip, a folder, or single files)

Pictures are matched by title ("shot 07", and "shot 07 fixed" wins). Clips are matched by
comparing their first frame with the pictures. Nothing already in media is overwritten.
"""
import math
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from build_episode import load
from make_video import TYPES, tool


def gather(sources, temp):
    files = []
    for src in map(Path, sources):
        if src.suffix.lower() == ".zip":
            with zipfile.ZipFile(src) as z:
                for i, info in enumerate(z.infolist()):
                    name = Path(info.filename.replace("\\", "/")).name  # ignore folders inside the zip
                    if info.is_dir() or Path(name).suffix.lower() not in TYPES["pictures"] | TYPES["clips"]:
                        continue
                    out = temp / f"{i:03d}" / name
                    out.parent.mkdir()
                    with z.open(info) as a, open(out, "wb") as b:
                        shutil.copyfileobj(a, b)
                    files.append(out)
        elif src.is_dir():
            files += [f for f in src.iterdir() if f.is_file()]
        else:
            files.append(src)
    return files


def small(path):
    raw = subprocess.run([tool("ffmpeg"), "-loglevel", "error", "-i", str(path), "-frames:v", "1", "-vf",
                          "scale=64:36:force_original_aspect_ratio=increase,crop=64:36,format=gray",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    mean = sum(raw) / len(raw)
    vec = [v - mean for v in raw]
    size = math.sqrt(sum(v * v for v in vec)) or 1
    return [v / size for v in vec]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    _, ep, folder = load(int(sys.argv[1]))
    pics, clips = folder / "media" / "pictures", folder / "media" / "clips"
    pics.mkdir(parents=True, exist_ok=True)
    clips.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        files = gather(sys.argv[2:], Path(t))
        best = {}
        for f in files:
            m = re.match(r"shot[ _-]*(\d+)", f.stem, re.I)
            if m and f.suffix.lower() in TYPES["pictures"] and 1 <= int(m[1]) <= len(ep["shots"]):
                fixed = "fixed" in f.stem.lower()
                if int(m[1]) not in best or fixed:
                    best[int(m[1])] = f
        for n, f in sorted(best.items()):
            if any(p.stem == f"{n:02d}" for p in pics.iterdir()):
                print(f"Picture {n:02d} already there, kept")
            else:
                shutil.copy2(f, pics / f"{n:02d}{f.suffix.lower()}")
        looks = {p.stem: small(p) for p in pics.iterdir() if p.stem.isdigit()}
        print(f"{len(looks)} pictures in place")
        missing = [n for n in range(1, len(ep["shots"]) + 1) if f"{n:02d}" not in looks]
        if missing:
            print("No picture yet for shots", missing)
        for f in (f for f in files if f.suffix.lower() in TYPES["clips"]):
            look = small(f)
            ranked = sorted(((sum(a * b for a, b in zip(look, v)), n) for n, v in looks.items()), reverse=True)
            clear = len(ranked) > 1 and ranked[0][0] > 0.6 and ranked[0][0] - ranked[1][0] > 0.15
            if not ranked or (ranked[0][0] < 0.9 and not clear):
                print('Best guesses:', [(n, round(v, 2)) for v, n in ranked[:2]])
                print(f"Not sure which shot this clip belongs to, left out: {f.name}")
                continue
            out = clips / f"{ranked[0][1]}{f.suffix.lower()}"
            if out.exists():
                print(f"Clip {out.name} already there, kept")
            else:
                shutil.copy2(f, out)
                print(f"Clip {f.name} is shot {ranked[0][1]} (match {ranked[0][0]:.2f})")


if __name__ == "__main__":
    main()
