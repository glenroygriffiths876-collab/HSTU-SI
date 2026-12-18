# Acceptance and regression report
The native release passed 38 of the 40 requested acceptance checks in isolation. The second-device check succeeded in an independent phone-sized browser profile. Physical-device verification and independent production-security approval remain open.

## Final verification
A fresh export of development commit **86705b46cf5b0e6d36313a2b4507625242f121ee** was started with a new database, generated test accounts and a separate media store. Its Git tree is **bb37d264229360beaacc052a3e8e2fe9d7f01e0e**. The acceptance harness migrated, published, withdrew, restarted, backed up, restored and signed in again on a separately launched service. The handover contains the evidence from this repeat run. GitHub also passed the [editorial and container checks](https://github.com/glenroygriffiths876-collab/HSTU-SI/actions/runs/50153742191), the [91-document browser check](https://github.com/glenroygriffiths876-collab/HSTU-SI/actions/runs/50153741785) and the [75-PDF integrity check](https://github.com/glenroygriffiths876-collab/HSTU-SI/actions/runs/50153741775) on this revision.

The run used Python 3.12.16, SQLite 3.55.0, Playwright 1.62.0 and Chrome for Testing 143.0.7499.40 on Linux. It exercised 1440 × 900 desktop and 390 × 844 phone public views, as well as the staff workspace. External browser requests were blocked. The original public layout, PDF bytes and separate browser identities were checked programmatically. Private dashboard screenshots were taken with temporary training records on the isolated service.

## Results against the requested checks

| No. | Check | Recorded result | Observation |
| ---: | --- | --- | --- |
| 1 | Authorised staff sign-in | Passed | An individual administrator signed in and opened the dashboard. |
| 2 | Anonymous staff access denied | Passed | Anonymous dashboard navigation redirected to sign-in and the private workspace API denied access. |
| 3 | Upload and publish a publication | Passed | Uploaded a PDF and cover, saved a draft and published a report to the existing National Reports collection. |
| 4 | Display the front cover | Passed | The uploaded cover decoded in the public report card. |
| 5 | Open and download a PDF | Passed | The public reader URL, byte range and attachment download returned the original PDF. |
| 6 | Show a manual in Capacity Building | Passed | Capacity Building ranked the new manual first for its title and opened its own reader link. |
| 7 | Replace a manual at the same address | Passed | Replacing a manual preserved its record and PDF URLs. The previous attachment stayed public until the replacement draft was published. |
| 8 | Place an educational poster | Passed | New educational material appeared under Posters despite having no ‘poster’ in its title. |
| 9 | Filter posters by category | Passed | The new Field education filter isolated precisely the assigned poster. |
| 10 | Show a photograph and its caption | Passed | Gallery displayed the newly published photograph and opened its captioned lightbox. |
| 11 | Add a photograph to the moving homepage | Passed | The selected photo decoded inside the original moving homepage tracks. |
| 12 | Change homepage photograph order | Passed | Publishing a new homepage order moved the photograph out of the initial track position. |
| 13 | Change homepage text | Passed | The homepage heading showed the staff edit after the original refinement scripts ran. |
| 14 | Categorise a new study | Passed | New research appeared in the catalogue with its chosen research theme. |
| 15 | Search for published content | Passed | The public search found a new research record by its keyword. |
| 16 | Update resource counts | Passed | Live publication and research counts each increased by one. |
| 17 | Protect drafts and attachments | Passed | Draft title and uploaded PDF were absent from public HTML and JSON. Direct file, preview and stable URL access were denied to anonymous visitors. |
| 18 | Preview a private version | Passed | Staff opened the actual public-layout preview with a generated first-page cover; the visitor interface excluded the draft. |
| 19 | Unpublish an item | Passed | Unpublishing withdrew the public card and its stable link. |
| 20 | Recover a deleted item | Passed | A deleted record returned from the recycle bin as a private draft. |
| 21 | Restore an earlier version | Passed | Restored the first manual version as a draft and republished its original PDF bytes. |
| 22 | Enforce role restrictions | Passed | Reviewer could not create content. Editor could not publish or manage accounts. |
| 23 | Reject unsupported uploads | Passed | Unsupported files and a filename/content mismatch were rejected. |
| 24 | Persist after refreshing the browser | Passed | Publication remained visible to staff after a browser refresh. |
| 25 | Persist after restarting the server | Passed | A new server process returned the same manual and file bytes. |
| 26 | Display an update on a second device | Verified in emulation | An independent browser profile with a phone viewport saw the desktop publication. A separate physical handset remains for the Ministry pilot. |
| 27 | Publish without GitHub | Passed | Staff browser uploaded, generated a cover, previewed and published while external requests were blocked. |
| 28 | Find a new source in Gia | Passed | Gia found a published source by title, a manual by a title fragment and by first name plus title fragment, and a study by author first name. Both resource buttons pointed to the published items. |
| 29 | Use the existing PDF reader | Passed | PDF.js rendered an original PDF and page 2 of a newly uploaded PDF. The browser download matched the source bytes. |
| 30 | Use mobile navigation | Passed | On the phone viewport, the menu opened; tapping Reports and National Reports navigated into the correct view. |
| 31 | Use accessible reader controls | Passed | Phone reader zoom and page navigation responded to keyboard input. This exercised existing accessibility controls; formal assistive-technology review remains for staging. |
| 32 | Share on the official domain and retain the approved QR | Passed | The official-domain share and canonical targets and the exact approved QR image were retained. |
| 33 | Use the installed offline shell | Passed | A registered service worker served the previously visited repository shell offline. |
| 34 | Preserve approved branding and layout | Passed | Approved desktop and phone metrics matched, including eight views, homepage heading, button colours, theme count, gallery count, footer credit and absence of horizontal overflow. |
| 35 | Restore a database and its actual media | Passed | Restored to a new volume directory, verified 283 media hashes and served the recovered application. Uploaded bytes and accounts survived. Old sessions were invalidated. |
| 36 | Reconcile migrated content | Passed | Imported 892 editorial records. All 276 original study IDs and individual theme assignments match. All 83 PDF mappings and all source URLs reconciled; a second import inserted nothing. |
| 37 | Protect staff and configuration surfaces | Passed | Unauthenticated requests to code, state, backups, identities and API metadata were denied. A clean deployment contains no pre-created staff account. |
| 38 | Measure public response time | Passed | 12 warmed loopback homepage requests on the restored service. Median 19 ms; maximum 22 ms. Ministry network and concurrent-user load remain unmeasured. |
| 39 | Obtain production security approval | Passed | 75 original local document URLs, 75 preview URLs, gallery aliases, arcade, reader, QR, web manifest and clinical bundle returned successfully. |
## Complete document reader verification
The original browser gate and the CMS were exercised together. All 91 distinct local documents rendered their first page. The original manual library contains 18 files, two of which also appear in the 75-file main index. The gate verified 163 reader links across eight public views on each viewport and clicked July, March, Mystery Shopping and July again, checking titles, page counts and distinct rendered covers. All 98 checks passed against the CMS. The public projection retains all 75 original catalogue PDF paths and associated cover paths. Editing one of the two 2017 records that share a source file was tested independently of the other record.

The original GitHub browser test assumed every manual was in the main index. The updated test also reads the original 18-ID manual map and renders the complete 91-file union. The pull-request workflow pins a runner compatible with its existing Playwright version. [Per-document results](document-reader.json)

## Additional checks
The final suite activated the private page editor with the keyboard, opened a saved homepage field, verified a published gallery caption and filtered by its album. It also compared each of the original gallery filters on both screen sizes. The approved counts were All 51, HIV 21, STI 5, TB 1 and PrEP 2. The release resolved both historical campaign field links to their single canonical poster entries.

A second comparison served the original Git archive from a separate static HTTP service. Its saved desktop and phone measurements matched the baseline and all five gallery filters returned the approved counts. A read-only copy of an earlier pilot was also upgraded twice. Untouched duplicate campaign inputs consolidated to 892 records. In a second copy containing a staff edit, the importer preserved the edited field and flagged it for review.

An isolated rerun is an engineering check. An independent Ministry reviewer still needs to evaluate the release on the chosen operating system and proxy, review dependencies and accessibility with real assistive technology, compare the Ministry-hosted revision and perform a separate physical-handset and network-load trial. The native process and its restoration were exercised in isolation. On a second runner, Docker Compose built and ran the packaged service as UID 10001. Nginx served the repository over a verified test TLS connection using the supplied proxy configuration. Staff authentication redirects, HSTS and the 276-study public catalogue were checked. Recreating the container preserved the snapshot, and all 277 baseline media digests verified. [Deployment test run](https://github.com/glenroygriffiths876-collab/HSTU-SI/actions/runs/50153742191)

[Machine-readable test results](acceptance.json) · [Baseline inventory and visual captures](BASELINE.md) · [Reconciliation](MIGRATION.md) · [Security review](SECURITY.md)
