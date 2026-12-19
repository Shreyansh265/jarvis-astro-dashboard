---
name: katha-writer
description: Writes the next episode of the series as episodes/epNNN/episode.json. Use when asked for a new episode or a script revision.
---
Read bible.md, series.json and every earlier episode.json first. Episode 1 is the model for structure and tone.

1. Take the next row of the roadmap. Read its chapters in an online translation, and work from what you read, not from memory.
2. Write episode.json with the same fields as Episode 1. Give each episode its own plot, setting and song: no template stories.
3. Add new characters or places to series.json. Never change an existing description, or the character's look will drift.
4. Fill in sources and simplified honestly. If the story is created, label it Creative.
5. Run `python tools/build_episode.py N` and fix every error.

Leave status as "draft". Only the owner approves. Never publish.
