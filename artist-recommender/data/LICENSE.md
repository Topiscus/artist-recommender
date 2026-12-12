# Data licence and credits

The data files in this folder, `artists.sqlite` and `artists.map.json`, are
licensed under the **Creative Commons Attribution-NonCommercial-ShareAlike 3.0**
licence (CC BY-NC-SA 3.0): https://creativecommons.org/licenses/by-nc-sa/3.0/

You may share and adapt them for **non-commercial** purposes, as long as you
**credit the sources below** and release any adapted data under the **same
licence**. The source code of this project is licensed separately (MIT, see
`../LICENSE`).

## What the files contain and where it comes from

| Content | Source | Original terms |
|---|---|---|
| Artist vectors (embeddings) learned from listening histories, and the taste-map layout computed from them | [MLHD+](https://wiki.musicbrainz.org/MLHD%2B), published by the MetaBrainz Foundation, based on the Music Listening Histories Dataset (Vigliensoni & Fujinaga, ISMIR 2017) | Published openly for research; no explicit licence is stated. No listening histories or user identifiers are included here, only artist-level values derived from them. |
| Artist names, MusicBrainz IDs, type, area, start year and links | [MusicBrainz](https://musicbrainz.org), fetched through the [ListenBrainz](https://listenbrainz.org) API | CC0 (public domain) |
| Artist tags | MusicBrainz community tags, fetched through the ListenBrainz API | CC BY-NC-SA 3.0 |
| Listener counts | ListenBrainz | CC0 |

Because the files include MusicBrainz tags, the files as a whole are released
under CC BY-NC-SA 3.0 (the share-alike condition).

## Suggested attribution

> Artist data from MusicBrainz and ListenBrainz (MetaBrainz Foundation), tags
> CC BY-NC-SA 3.0. Artist similarities derived from the MLHD+ listening
> histories dataset (MetaBrainz Foundation).

This project is not affiliated with or endorsed by the MetaBrainz Foundation.
For uses beyond non-commercial research and personal projects, contact
MetaBrainz about the MLHD+ data. The data is provided as is, without warranty.
