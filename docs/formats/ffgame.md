# Games made with FFArchitect (`.ffgame`)

*2026-12-25. Confidence: HIGH, the format is ours. [Format index](README.md)*

An `.ffgame` holds what its maker changed and made, and never the original's files. FFArchitect writes it, FFSeraph's
launcher plays it, and FFOracle reads it over your own Final Fantasy Dimensions files. The specification is FFSeraph
`docs/GAME_LIBRARY.md`; `ffd/containers/ffgame.py` is an independent reader of it.

## Use it

Load the Android game data in **Project → Sources**, then choose the file in the field **FFArchitect game**, or choose both with
**Add files…**. Every page then shows the game: its maps, texts, records, pictures and songs. **Remove** brings the original
back. Your files are not changed, and nothing is written to disk. A `.ffdproj` project keeps both.

The Save Editor finds the game of a save by itself when the save lies in FFSeraph's library:
[Saves of games made with FFArchitect](saves.md#save-editor-project--save-editor).

A project of FFArchitect (`.ffarchitect`) cannot be opened here. Make a game file from it: *Game → Make a game file*.

## What is in it

| Entry | Holds |
| --- | --- |
| `game.json` | id, title, author, version, save number, the sizes and SHA-256 of the original's files it stands on, and of every result |
| `changes/<file>` | A changed data file as pieces: copies out of the original's files, and new bytes |
| `files/<file>` | A picture (PNG) or sound (Ogg Vorbis) of the maker's own |
| `pictures/<file>` | A picture drawn over one of the original's, as pieces of its RGBA pixels and new pixels |

`GameFile(path)` checks the file. `build(get)` compares the original's files, puts the pieces together and compares each
result. Pictures are compared by their pixels, since every extractor packs them in its own way. The names are those of
extraction (`msg0.msd`, `mc1_0.png`); the raw names of the expansion file (`msg0.dat`) work as well.

`GameAssets(base, game)` is an `AssetSource` that shows the game's files first. `merged(files, game)` is the same as a whole
dictionary, which `FFData.set_game` puts in the place of `obb_files`; `FFData.retail` stays the original. The chiptune version
(`sndc…`) of a song that the maker replaced is left out, as in the launcher.

A game that was made from the other Android edition names the file that differs: 1.1.9 and 1.2.0 differ only in
`system_message.msd`. A file lists under `needs` what its reader must be able to do. This one knows `own pictures and sounds`; anything
else is refused: "needs a newer FFOracle".

Tests: `tests/test_ffgame.py`, with invented files only.
