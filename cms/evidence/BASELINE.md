# Repository before CMS implementation

The starting development branch and main both pointed at `4ad90ca5e9d89b96562dbbef32ba854a4e872cf7`. The commit is the recovery point. The complete Git object inventory, including byte size and path for each of 454 files, is in [tracked-tree.txt](baseline/tracked-tree.txt). Isolated Chromium measurements and screenshots of the approved page are in [baseline](baseline/). The phone test used a 390 × 844 viewport and the desktop test used 1440 × 900. Both loaded all eight views, 18 manuals, 51 gallery images, three animated tracks, 276 studies and 15 objectives. Both recorded zero uncaught page errors.

| Surface | Original implementation and dependencies |
| --- | --- |
| Home, Capacity, Research, Reports, Data Audit, Services, Resources, Gallery | Eight hash-routed views in index.html. The inline scripts and final-refinements-930.js apply the approved responsive layout, colours, animations, navigation and delayed refinements. |
| Reports, research, agenda, learning and directory | research-catalogue.json, repository-content.json, static resource cards and embedded service lists. shanille-refinements.js has additional legacy J-MERG routing and research behaviour. The JSON, static HTML and timed script changes overlap. |
| Manuals, posters, photographs | Embedded manual records, local-PDF map, gallery declarations, file maps, duplicated collage tracks and multiple gallery classification passes. PDF catalogue contains 83 source mappings, including 75 localised documents and eight remote references. |
| PDF delivery | pdf-reader.html, local vendor/pdfjs distribution, documents/pdf-library, media/pdf-previews, cover art and static aliases. |
| Gia, accessibility and applications | DOM/JSON search, scripts/clinical-reference-bundle.js, reader and keyboard controls, health-snake.html, web manifest, icons and service worker. Hash navigation, official-domain sharing, QR artwork, bylines, logos, legal attributions and footer are application-owned. |
| Other files | Existing checks, migration utilities, manifests, diagnostics, CSV inventories, historic QA and maintenance workflows are listed individually in the Git inventory. These are not public CMS editing tools. |
| External resources | Existing outbound reference, directory, training and source links, external branding image and existing image fallbacks. Core public scripts, PDF.js, service worker and main visual assets are bundled. |

The GitHub Pages index retrieved during the audit matched the baseline file byte-for-byte (SHA-256 `508502b6a6dfdd323d54935830346720fe22f6ee75e94a3e716a54e543c0508c`). Both public domains exposed the same eight-section repository and indexed homepage text. The direct Ministry homepage request returned HTTP 403 from this environment. Exact Ministry assets, server configuration and release revision require comparison by its hosting team. No production credentials or administrative traffic were used.

The existing design contract documents an unresolved physical-phone first-tap issue. The old live inspection script also checks a superseded service-worker name. The CMS baseline uses measured content and runtime behaviour. This record is dated 16 December 2026, Jamaica time.
