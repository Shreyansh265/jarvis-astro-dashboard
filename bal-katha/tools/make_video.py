"""Join pictures, clips, voices and music into a finished episode. Never uploads anything.

python tools/make_video.py 1 --draft   preview, with cards where pictures are missing
python tools/make_video.py 1           final, refuses to run if anything is missing

Files go in episodes/epNNN/media/, named by shot number:
  pictures/07.png   clips/07.mp4   voices/07.m4a   songs/04.mp3   effects/07.mp3
  music/background.mp3 (any name)
  aivoices/07a.wav (from ai_voices.py, used where you have no recording of your own)
Several files for one shot play in order: 07a.m4a, 07b.m4a.
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

from build_episode import MAX_SECONDS, check, load

ROOT = Path(__file__).resolve().parent.parent
FPS, W, H = 24, 1280, 720
VERSION = 3  # raise when the picture recipe changes, so saved shots are remade
LEAD, TAIL, GAP = 0.6, 0.8, 0.35  # seconds of quiet around and between recordings
TYPES = {
    "pictures": {".png", ".jpg", ".jpeg", ".webp"},
    "clips": {".mp4", ".mov", ".webm", ".mkv"},
    "voices": {".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac"},
}
TYPES["aivoices"] = TYPES["songs"] = TYPES["effects"] = TYPES["music"] = TYPES["voices"]
ENCODE = ["-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-r", str(FPS)]
COVER = "scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"
# Every shot must carry the same colour settings, or players can glitch where shots join.
COLOUR = ("scale={w}:{h}:out_color_matrix=bt709:out_range=tv,format=yuv420p,"
          "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709:chroma_location=left").format(w=W, h=H)


def tool(name):
    local = next((ROOT / "tools" / "ffmpeg").rglob(name + ".exe"), None)
    found = str(local) if local else shutil.which(name)
    if not found:
        sys.exit(f"{name} was not found in tools/ffmpeg")
    return found


def run(args, cwd):
    done = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *map(str, args)],
                          cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode:
        raise RuntimeError(done.stderr.strip()[-1500:])


def length(path):
    done = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                          capture_output=True, text=True)
    try:
        return float(done.stdout.strip())
    except ValueError:
        sys.exit(f"Cannot read this file, please save it again: {path}")


def find_media(folder):
    """Return {kind: {shot number: [files]}} plus names that do not fit the pattern."""
    media, odd = {}, []
    for kind, types in TYPES.items():
        (folder / kind).mkdir(parents=True, exist_ok=True)
        media[kind] = {}
        for f in sorted((folder / kind).iterdir(), key=lambda p: p.name.lower()):
            if f.name.startswith(".") or not f.is_file():
                continue
            m = re.fullmatch(r"(\d+)[a-z]?", f.stem.lower())
            if f.suffix.lower() not in types or (kind != "music" and not m):
                odd.append(f"{kind}/{f.name}")
            else:
                media[kind].setdefault(int(m[1]) if kind != "music" else 0, []).append(f)
    return media, odd


def move_filter(n, frames, after_clip):
    """Slow, smooth camera move. Eases in and out, so it can follow a clip without a jump."""
    p = f"(0.5-0.5*cos(PI*min(on/{max(frames - 1, 1)},1)))"
    style = 0 if after_clip else n % 4
    z = 0.08
    if style == 0:    # zoom in
        l = r = f"{z / 2}*{p}"
    elif style == 1:  # zoom out
        l = r = f"{z / 2}*(1-{p})"
    elif style == 2:  # drift right
        l, r = f"{z}*{p}", f"{z}*(1-{p})"
    else:             # drift left
        l, r = f"{z}*(1-{p})", f"{z}*{p}"
    t = b = f"({l}+{r})/2"
    return (f"perspective=x0='W*({l})':y0='H*({t})':x1='W*(1-({r}))':y1='H*({t})'"
            f":x2='W*({l})':y2='H*(1-({b}))':x3='W*(1-({r}))':y3='H*(1-({b}))'"
            f":interpolation=linear:sense=source:eval=frame")


def still(src, out, n, frames, cwd, after_clip=False, move=True):
    big = COVER.format(w=1920, h=1080)
    run(["-i", src, "-vf", f"{big},format=yuv444p,loop=loop=-1:size=1,setpts=N/{FPS}/TB,fps={FPS},"
         f"{move_filter(n, frames, after_clip) if move else 'null'},{COLOUR}", "-frames:v", frames, *ENCODE, out], cwd)


def card(n, shot, out, cwd):
    """Plain card for a missing picture, used only in drafts."""
    (cwd / "card.txt").write_text(f"Shot {n}\n\n" + textwrap.fill(shot["action"], 52), encoding="utf-8", newline="\n")
    font = "C\\:/Windows/Fonts/segoeui.ttf"
    run(["-f", "lavfi", "-i", f"color=0x0f5c66:s=1920x1080", "-frames:v", 1, "-vf",
         f"drawtext=fontfile='{font}':textfile=card.txt:expansion=none:fontcolor=0xfff0b8:fontsize=56"
         ":line_spacing=18:x=(w-tw)/2:y=(h-th)/2", out], cwd)


def make_shot(n, shot, frames, media, cwd, first, last):
    """Make the silent video for one shot, or reuse it if nothing changed."""
    clips, pics = media["clips"].get(n, []), media["pictures"].get(n, [])
    used = clips + pics[:1]
    stamp = json.dumps([VERSION, frames, first, last, shot["action"] if not used else "",
                        [(str(f), f.stat().st_size, f.stat().st_mtime_ns) for f in used]])
    key = hashlib.sha1(stamp.encode()).hexdigest()[:12]
    out = cwd / f"shot{n:02d}-{key}.mp4"
    if out.exists():
        return out, False
    for old in cwd.glob(f"shot{n:02d}-*.mp4"):
        old.unlink()
    pieces, left = [], frames
    for i, clip in enumerate(clips):
        if left <= 0:
            break
        take = min(left, max(1, int(length(clip) * FPS)))
        piece = cwd / f"piece{i}.mp4"
        run(["-i", clip, "-vf", f"fps={FPS},{COVER.format(w=W, h=H)},{COLOUR},tpad=stop_mode=clone:stop_duration=1",
             "-frames:v", take, *ENCODE, piece], cwd)
        pieces.append(piece)
        left -= take
    if left > 0:
        if pieces:  # carry on from the clip's own last picture
            src = cwd / "last.png"
            run(["-sseof", "-0.5", "-i", pieces[-1], "-update", 1, src], cwd)
        elif pics:
            src = pics[0]
        else:
            src = cwd / "card.png"
            card(n, shot, src, cwd)
        rest = cwd / "rest.mp4"
        still(src, rest, n, left, cwd, after_clip=bool(pieces), move=bool(pieces or pics))
        pieces.append(rest)
    (cwd / "pieces.txt").write_text("".join(f"file '{p.name}'\n" for p in pieces), encoding="utf-8")
    fades = []
    if first:
        fades.append("fade=t=in:st=0:d=0.7")
    if last:
        fades.append(f"fade=t=out:st={frames / FPS - 0.7:.3f}:d=0.7")
    temp = cwd / "temp.mp4"
    run(["-f", "concat", "-i", "pieces.txt", "-vf", ",".join(fades + [COLOUR]), "-frames:v", frames, *ENCODE, temp], cwd)
    temp.replace(out)
    for p in pieces:
        p.unlink(missing_ok=True)
    return out, True


def make_sound(n, frames, speech, effects, cwd):
    """One wav, exactly as long as the shot: recordings in order, effects underneath."""
    seconds = frames / FPS
    # Silence goes first: it sets the clock, so quiet openings are kept and nothing drifts.
    args, graph, mix, at = ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"], [], ["[0:a]"], LEAD
    fmt = "aformat=sample_rates=48000:channel_layouts=stereo"
    for i, (f, dur) in enumerate(speech, 1):
        args += ["-i", f]
        graph.append(f"[{i}:a]{fmt},loudnorm=I=-17:TP=-2:LRA=11,{fmt},adelay={int(at * 1000)}:all=1,aresample=async=1:first_pts=0[a{i}]")
        mix.append(f"[a{i}]")
        at += dur + GAP
    for f in effects:
        i = len(mix)
        args += ["-i", f]
        graph.append(f"[{i}:a]{fmt},volume=0.4[a{i}]")
        mix.append(f"[a{i}]")
    graph.append(f"{''.join(mix)}amix=inputs={len(mix)}:normalize=0:duration=first,atrim=0:{seconds:.6f}[out]")
    out = cwd / f"sound{n:02d}.wav"
    run([*args, "-filter_complex", ";".join(graph), "-map", "[out]", "-c:a", "pcm_s16le", out], cwd)
    if abs(length(out) - seconds) > 0.02:
        raise RuntimeError(f"Sound is {length(out):.2f}s but the picture is {seconds:.2f}s")
    return out


def stamp(t):
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def captions(rows):
    """Estimated timings: each shot's talking time is shared out by line length."""
    out = []
    for lines, start, talk in rows:
        total = sum(len(t) for _, t in lines)
        t = start + LEAD
        for _, text in lines:
            end = t + talk * len(text) / total
            count = len(textwrap.wrap(text, 80))
            parts = textwrap.wrap(text, max(len(text) // count + 10, 20)) if count > 1 else [text]
            for k, p in enumerate(parts):
                a, b = t + (end - t) * k / len(parts), t + (end - t) * (k + 1) / len(parts)
                out.append(f"{len(out) + 1}\n{stamp(a)} --> {stamp(b)}\n{textwrap.fill(p, 42)}\n")
            t = end
    return "\n".join(out)


def main():
    global FFMPEG, FFPROBE
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser()
    ap.add_argument("number", type=int)
    ap.add_argument("--draft", action="store_true")
    opt = ap.parse_args()
    FFMPEG, FFPROBE = tool("ffmpeg"), tool("ffprobe")
    series, ep, folder = load(opt.number)
    problems = check(series, ep)
    if problems:
        sys.exit("\n".join(problems))
    media, odd = find_media(folder / "media")
    shots = ep["shots"]
    if odd:
        print("Ignored, the name or type does not fit (use the shot number, like 07.png):\n  " + "\n  ".join(odd))
    ai = [n for n in media["aivoices"] if not media["voices"].get(n) and not media["songs"].get(n)]
    for n in ai:  # your own recordings always win
        media["voices"][n] = media["aivoices"][n]
    tunes = folder / "songs.json"
    sung = set(json.loads(tunes.read_text(encoding="utf-8"))["songs"]) if tunes.exists() else set()
    if ai:
        print(f"AI voices used in {len(ai)} shots")
    no_pic = [n for n in range(1, len(shots) + 1) if not media["pictures"].get(n) and not media["clips"].get(n)]
    no_voice = [n for n, s in enumerate(shots, 1)
                if s["lines"] and not media["voices"].get(n) and not media["songs"].get(n)]
    for label, gaps in (("picture or clip", no_pic), ("voice or song", no_voice)):
        if gaps:
            print(f"Shots with no {label}: {', '.join(map(str, gaps))}")
    if not media["music"]:
        print("No background music yet")
    if (no_pic or no_voice) and not opt.draft:
        sys.exit("Not finished yet. Add the files above, or make a draft to preview.")

    build, output = folder / "build", folder / "output"
    build.mkdir(exist_ok=True)
    output.mkdir(exist_ok=True)

    plan, frame_at = [], 0
    for n, s in enumerate(shots, 1):
        speech = [(f, length(f)) for f in media["voices"].get(n, []) + media["songs"].get(n, [])]
        talk = sum(d for _, d in speech) + GAP * max(len(speech) - 1, 0)
        seconds = max(s["sec"], LEAD + talk + TAIL) if speech else s["sec"]
        if seconds > s["sec"]:
            print(f"Shot {n}: recording is longer than planned, shot grows from {s['sec']}s to {seconds:.0f}s")
        frames = round(seconds * FPS)
        plan.append((n, s, frames, frame_at, speech, talk or s["sec"] - LEAD - TAIL))
        frame_at += frames
    total = frame_at / FPS
    if total > MAX_SECONDS:
        message = f"Episode is {total / 60:.1f} minutes, over the 15 minute limit. Shorten some recordings."
        if not opt.draft:
            sys.exit(message)
        print(message)

    videos, sounds = [], []
    for n, s, frames, _, speech, _ in plan:
        first = n == 1 or shots[n - 2]["part"] != s["part"]
        last = n == len(shots) or shots[n]["part"] != s["part"]
        try:
            video, fresh = make_shot(n, s, frames, media, build, first, last)
            videos.append(video)
            sounds.append(make_sound(n, frames, speech, media["effects"].get(n, []), build))
        except RuntimeError as err:
            sys.exit(f"Shot {n} failed:\n{err}")
        print(f"Shot {n} of {len(shots)} {'made' if fresh else 'unchanged'}")

    (build / "videos.txt").write_text("".join(f"file '{p.name}'\n" for p in videos), encoding="utf-8")
    (build / "sounds.txt").write_text("".join(f"file '{p.name}'\n" for p in sounds), encoding="utf-8")
    args = ["-f", "concat", "-i", "videos.txt", "-f", "concat", "-i", "sounds.txt"]
    if media["music"]:
        songs = [f"between(t,{a / FPS:.2f},{(a + f) / FPS:.2f})" for n, _, f, a, _, _ in plan
                 if media["songs"].get(n) or str(n) in sung]
        quiet = f",volume=0:enable='{'+'.join(songs)}'" if songs else ""
        args += ["-stream_loop", -1, "-i", media["music"][0][0]]
        sound = (f"[2:a]aformat=sample_rates=48000:channel_layouts=stereo,loudnorm=I=-34:TP=-6,"
                 f"aresample=48000{quiet},atrim=0:{total:.3f},afade=t=out:st={total - 4:.3f}:d=4[m];"
                 f"[1:a][m]amix=inputs=2:normalize=0:duration=first[a]")
    else:
        sound = "[1:a]anull[a]"
    name = f"episode-{opt.number:03d}{'-draft' if opt.draft else ''}"
    temp = output / "unfinished.mp4"
    print("Joining everything...")
    try:
        run([*args, "-filter_complex", f"{sound};[a]alimiter=limit=0.9:level=0[out]", "-map", "0:v", "-map", "[out]",
             "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart", temp], build)
    except RuntimeError as err:
        sys.exit(f"Joining failed:\n{err}")
    temp.replace(output / f"{name}.mp4")
    rows = [(s["lines"], a / FPS, talk) for _, s, _, a, _, talk in plan if s["lines"]]
    (output / f"{name}.srt").write_text(captions(rows), encoding="utf-8")
    print(f"Done, {int(total // 60)}:{int(total % 60):02d} long: {output / (name + '.mp4')}")


if __name__ == "__main__":
    main()
