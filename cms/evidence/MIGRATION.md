# Migration reconciliation
The migration reads the tracked public site, embedded data literals, catalogues and original files at baseline 4ad90ca5e9d89b96562dbbef32ba854a4e872cf7. It runs in one SQLite write transaction. A completed installation records its import and subsequent restarts reuse it. The importer rejects a missing local source or an unaccounted catalogue URL.

| Collection | Original independently editable items | Imported items |
| --- | ---: | ---: |
| Research records | 276 | 276 |
| Manuals and guidelines | 18 | 18 |
| Publications and reports | 36 | 36 |
| Posters and educational materials | 6 | 6 |
| Gallery photographs | 51 | 51 |
| Service-directory entries | 383 | 383 |
| Other resources | 57 | 57 |
| Page text and link fields | 64 | 64 |
| Homepage introduction | 1 | 1 |
| **Total** | **892** | **892** |

The research identity and all 302 assignments across 15 themes match the source catalogue. The original homepage uses 29 distinct photographs across 60 tiles in three repeated tracks. Fifty-one original gallery images remain. Source photographs can be used in both locations. The database retains 284 file aliases backed by 277 distinct binary objects. The 83 main PDF source mappings include 75 local PDFs and eight external sources. The separate 18-file manual library overlaps the main index in two places. All 91 distinct local PDFs opened in the browser. The migration reported zero unmapped repository URLs and zero unmapped PDF URLs.

## Duplicates investigated
- Both the page-text importer and the poster importer encountered the two existing *Get Back on Track* print links. This produced 894 candidate rows. Each link now has one editable poster record. The two earlier field identifiers resolve to the corresponding poster. On an earlier pilot database the reconciliation checks for staff revisions before consolidating an imported field. Any earlier staff edits are left intact and reported under preservedPilotEdits.
- *National HIV Programme Report (2017)* and *HSTU Annual Report (2017)* are two existing titles that point to the same source PDF. Both titles, their placements and record identifiers are preserved. Storing identical bytes once prevents an additional copy of the file.
- The approved gallery gave archive images descriptive theme metadata while excluding them from the four named gallery filters. The migrated baseline preserves those filter results. When staff publish an updated classification the public gallery uses the chosen categories.
- Two legacy print links previously disappeared during the approved public page's layout pass. They remain manageable, with their original visibility on the migrated site. Publishing an edit makes the managed poster visible in its selected collection.

## Scope of comparison
This reconciliation compares the checked-in release to a fresh Ministry-style installation. GitHub Pages returned a homepage identical to the baseline. Direct retrieval of the official server's homepage for a byte comparison returned HTTP 403 in this environment. Confirm the Ministry deployment revision and locally added assets before cutover.

The machine-readable report contains both totals, source mappings, stable alias IDs and the preserved-edit list. [migration.json](migration.json)
