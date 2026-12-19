# Making episodes for free

Limits read from the official help pages on 11 December 2026. Re-check them before relying on them.

| Job | Free tool | Limit |
|---|---|---|
| Pictures | Google Flow | Up to 20 best-quality or 400 standard images a day |
| Moving clips | Google Flow, Veo 3.1 Lite | 50 credits a day, 10 per clip: five 8-second clips |
| Voices | `tools/ai_voices.py` on this PC, or family recordings | Your own recordings always replace the AI ones |
| Music | YouTube Audio Library | Choose "Attribution not required" |
| Songs | `tools/ai_voices.py` sings the tunes in `songs.json`, or sing them yourselves | Suno's free plan is non-commercial, so do not use it |
| Joining it all | ffmpeg on this PC | None |
| Posting | Metricool free plan | 1 brand, 20 posts a month |

## Plan for one episode

1. Day 1: character pictures, then one picture for each of the 36 shots.
2. Days 1 to 5: five moving clips a day, 25 in total, for the most important shots.
3. Every other shot uses its picture with a slow zoom or drift.
4. Record voices and the two songs.
5. Join, watch fully, approve, upload in YouTube Studio.

Moving video for all 36 shots would need at least 21 days of free credits.

## Watch out for

- Flow needs a Google account verified as 18 or older.
- Free clips made in India, South Korea or Vietnam carry a visible watermark.
- Free video may be unavailable from about 2 to 5 PM UTC.
- Confirmed on 11 December 2026: free clips download at 720p, with no visible watermark on the one checked.
- Not confirmed: the exact commercial-use terms. Read them before publishing.
- Use drawn characters only. Never upload photos of real children.

## Joining the episode

1. Open `episodes/ep001/media`. Put files in `pictures`, `clips`, `voices`, `songs`, `effects` or `music`.
2. Name each file by its shot number: `07.png`, `07.mp4`, `07.m4a`. For two parts use `07a` and `07b`. Music can have any name; the first file is used.
3. Double-click `Make episode.bat`. Choose draft to preview at any time, or final when everything is there.
4. The result is in `episodes/ep001/output`, with a captions file for YouTube. Caption times are estimates, so check them in YouTube Studio.

- A clip's own sound is not used. Put wanted sounds in `effects`.
- If a recording is longer than planned, the shot grows to fit. A final episode over 15 minutes is refused.
- Songs replace the background music while they play.
- The first full run can take about half an hour on this PC. After that only changed shots are remade.
- It never uploads anything.

## Bringing in pictures and clips from Google Flow

1. Title pictures by shot, like `shot 07`. A corrected one is `shot 07 fixed`.
2. In Flow, click one item while holding Ctrl, press Ctrl+A, right-click, choose Download, then Save.
3. Run `python tools/import_flow.py 1 "path to the zip"`. It files pictures by title and matches clips by looking at them.

## AI voices and songs

`tools/voice/env/Scripts/python tools/ai_voices.py 1` makes them all. Add `--shot 5` to remake one.
Character voices and the pronunciation of names are at the top of that file. To use your own recording, save it in `voices` or `songs` with the shot number.
