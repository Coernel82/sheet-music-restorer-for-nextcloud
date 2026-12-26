# Changelog

## 1.9.1

- New, off by default: an AI (Claude, needs your own API key) checks titles and file names. Corrections are applied only if every word is found in the piece and nothing from the old name is lost; everything else becomes a suggestion under *Menu → File names*.
- The player now looks like one: large play/pause button, seek bar with elapsed and total time.
- The list of playable pieces can be searched.
- Pieces made of single page images get a proper title from the naming pattern instead of the name of the first image.
- Status page: whatever is running right now is highlighted.
- Fixed: the web server crashed when several page previews were rendered at the same time.
- New: read-only MCP server, so that AI programs such as Claude can search your collection.
- New: enter or remove the optional Anthropic API key under *Menu → Settings*.
- Fixed two crashes when a slur or stem touches the right page edge.
- Items that fail four times in a row are set aside for a day instead of blocking the queue.
- Upside-down pages are recognised more reliably; when in doubt, the lyrics decide.
- Part numbers ("Part 1", "Part 2") are kept when files are renamed.

## 1.9.0

First public release.
