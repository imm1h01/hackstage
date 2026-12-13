# Real niche catalog enrichment

The verified catalog uses MusicBrainz artist IDs and attributed musical releases, with ListenBrainz community counts where measured. A refresh preserves the existing release, country, listening and public-interest evidence. Missing measurements remain unavailable.

Run the acquisition and enrichment commands from `vybe-intelligence`:

```powershell
uv run --locked python -m scripts.build_niche_artist_catalog --stage discover --target 1200 --regions Europe Africa Asia --seconds 120
uv run --locked python -m scripts.build_niche_artist_catalog --stage genres --limit 1200 --seconds 180
```

Discovery rotates MusicBrainz country searches and retains candidates only after checking recorded release credits and the ListenBrainz community visibility threshold. Genre enrichment processes all verified identities within the supplied limit and deadline. It fetches MusicBrainz genre tags exposed by ListenBrainz and reads Wikidata genre statements from the artist's linked Wikidata identity. It drops contradictory MusicBrainz IDs and deprecated statements. The catalog exposes `genre_sources` per genre alongside `genres`. Successful provider lookups are checkpointed for 30 days, and failed providers can be retried on a later run.

[MusicBrainz API](https://musicbrainz.org/doc/MusicBrainz_API) · [ListenBrainz artist metadata](https://listenbrainz.readthedocs.io/en/latest/users/api/metadata.html#get--1-metadata-artist-) · [Wikidata data access](https://www.wikidata.org/wiki/Help:Data_access)
