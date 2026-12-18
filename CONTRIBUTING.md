# Contributing

Thanks for looking. This is a small fan project; issues and pull requests are welcome.

- **Never include game content** (maps, textures, static meshes, sounds, music, extracted packages) or rendered
  floor plans of stock maps. The repository ships code and documentation only.
- **Never include other people's names** or your own private paths. Enable the privacy hook once per clone:
  `git config core.hooksPath .githooks`, and add your private terms to `config.json` (`"privateTerms": [...]`).
- Keep UT2004 code here and UT99 code in the UT99 AI Toolkit: the engines and file formats differ.
- Describe how you tested: which maps (and game types), which UT2004 version.
- `CLAUDE.md` lists the binary-format traps that are already solved. Please read it before debugging the readers.
- Keep `.agents/skills` (Codex) and `.claude/skills` (Claude Code) in sync.
