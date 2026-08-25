# Dev Notes

Informal notes kept during development. Useful for the next person who picks this up.

## Decisions
- Used WRI Aqueduct rather than the JRC GloFAS-derived layers because Aqueduct ships ready-clipped scenario-explicit rasters and is documented with a clear methodology note.
- Picked NorESM1-M for the Aqueduct future scenario for reproducibility, even though it is not the median GCM. Sensitivity to GCM choice is acknowledged in the limitations.
- Linear MN-CRI to export-at-risk mapping (cap at 50%) is a transparent assumption, not an estimate. Documented in methodology.md.

## Things that almost broke
- ERA5-Land monthly retrieval queues can sit at "queued" for 20+ minutes the first time per dataset per CDS account. Patience or scheduled overnight runs help.
- UN Comtrade public preview is rate-limited; a polite 0.5s delay is enforced. With 6 buyers × 3 HS × 11 years that's ~99 seconds, fine.
- Folium HTML embedded inside a parent template: extracted body fragment to avoid nested <html>.

## TODO (honest, not finished yet)
- Replace linear corridor geometry with the actual toll route polyline from OSM and rerun sensitivity.

## Open questions
- Whether the buyer set should include Egypt for some sub-periods. Current evidence for 2022–2024 puts Mexico above Egypt; revisit at the next refresh.

## Facility coordinate source
- Port and industrial estate coordinates fetched at runtime from
  OpenStreetMap via the Nominatim public API.
- Citation: OpenStreetMap contributors (2025), www.openstreetmap.org.
- Fallback constants are documented in code with Wikipedia infobox as source.
- This keeps the project fully reproducible: anyone running the pipeline
  gets identical coordinates from the same public source.