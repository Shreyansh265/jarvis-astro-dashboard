# Bal Katha

A children's animated Ramayan series. Working name: Kathavan: Little Itihas.

- `bible.md`: the world, family, rules and first 30 episodes
- `series.json`: fixed looks for characters and places, used in every prompt
- `episodes/ep001/script.md`: Episode 1 to read
- `episodes/ep001/studio.html`: Episode 1 with copy buttons
- `free-workflow.md`: free tools and their limits
- `tools/import_flow.py`: files a Google Flow download into the episode
- `tools/ai_voices.py`: makes the AI voices, songs and background music
- `Make episode.bat`: double-click to join pictures, clips, voices and music into the episode
- `.claude/agents/`: katha-writer, katha-checker, insta-agent, social-agent

## How an episode moves

1. katha-writer drafts, then katha-checker reviews against the sources.
2. **You approve the script.** No money is spent on video before this.
3. Video and voices are made, then edited.
4. **You watch the whole video and publish it** in YouTube Studio.
5. insta-agent and social-agent put posts into the approval queue. **You approve them.**

Build or re-check an episode: `python tools/build_episode.py 1`

## Not switched on yet

There are no channels, video account or daily schedule. The agents run only when asked. To use them, open Claude Code in this folder.
