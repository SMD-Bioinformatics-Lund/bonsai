## [Unreleased] 

### Added

- Show the TB-Profiler drug interpretation above the variants table and on the sample summary: the call per drug (`R`, `R (high)`, `R (low)`, `W`), the variants or rules behind it, intrinsic resistance and the resistance type. [#717](https://github.com/SMD-Bioinformatics-Lund/bonsai/issues/717)
- Tag high level resistance (HI) beside the existing low level tag and print the catalogue comment under each variant, so WHO v3 rules such as the ahpC compensation are visible. [#717](https://github.com/SMD-Bioinformatics-Lund/bonsai/issues/717)
- Add rifapentine, prothionamide, terizidone and pretomanid to the antibiotic list. [#717](https://github.com/SMD-Bioinformatics-Lund/bonsai/issues/717)

### Fixed

- Leave out the annotation source badge when a variant annotation has no source, instead of rendering an empty badge. [#717](https://github.com/SMD-Bioinformatics-Lund/bonsai/issues/717)

### Changed

- Preselect the curation resistance level from TB-Profiler, low only when the drug call is `R (low)`. The curator can still change it. [#717](https://github.com/SMD-Bioinformatics-Lund/bonsai/issues/717)
- Rename `d-cycloserine` to `cycloserine` in the antibiotic list, which is what TB-Profiler calls it. [#717](https://github.com/SMD-Bioinformatics-Lund/bonsai/issues/717)

## [v3.0.0]

### Added

- Add optional PVL and MRSA/MSSA columns for Staphylococcus samples, with summaries saved on upload. [#704](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/704)
- Add a script to preview and refresh PVL, MRSA/MSSA, STX and OH summary fields for selected samples. [#710](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/710)
- Let Doctor alerts display UUIDs, Lab IDs, or LIMS IDs and group samples with the same findings into copyable columns. [#695](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/695)
- Add configurable SKA and MinHash check timeouts to Doctor via `--ska-timeout SECONDS` and `--minhash-timeout SECONDS`. [#695](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/695)
- Add an Edit group shortcut for admins on the group Summary and QC pages. [#690](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/690)
- Add Doctor alert output for cron with a configurable list of affected samples per check. Doctor checks SKA and MinHash by default and offers alignment checks via `--include-alignments`. [#667](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/667)
- Add a green selection icon to basket notice groups to keep only their samples in the basket and recheck compatibility. [#666](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/666)
- Show a spinner and status message while basket MLST/cgMLST compatibility checks are running. [#665](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/665)
- Add subtle red trash icons at the end of basket notice category headers so whole assay, scheme, locus-set, or missing-typing groups can be removed at once. [#665](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/665)
- Show a live selected-sample count beside "Show only selected" on sample tables, including selections across pages and filters. [#664](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/664)
- Add an "Empty basket" button beside "Add to basket" on individual group Summary and QC pages, using the existing basket clear action. [#643](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/643)
- Add an "Empty basket" button beside "Add to basket" on the main screen, using the existing basket clear action without opening the basket. [#638](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/638)
- Add a reset icon to bulk QC and to the sample Summary, Metadata, and Variants QC forms to set the status to Un695ocessed and clear any 695evious failure action and comment. [#681](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/681)
- Show alphabetically sorted visible group membership links below Metadata in the sample sidebar on Summary, Variants, and Metadata pages, with separate messages for no memberships, no visible memberships, and failed lookups. [#636](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/636)
- Add configurable top bar background color, light/dark navigation text, and an optional instance label through frontend environment variables. [#615](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/615)
- Add `bonsai-api doctor --output PATH` to check all samples for potentially missing alignment, SKA, and MinHash data, show scan counts and worker status on stderr, 695int summary statistics, and write detailed findings and incomplete checks to a TSV report. [#577](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/577)
- Have `doctor` check files through the SKA and MinHash workers, and verify that MinHash signatures are available for similarity searches, respecting failed-QC exclusions and signatures shared by multiple samples. [#577](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/577) 
- Display the current Bonsai version below the tree logo in the navigation bar, linking to the changelog. [#558](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/558)
- Groups carry a `group_key`, a stable name such as `saureus` that uploads use to reference a group while the API keeps generating `group_id`. The key is unique, required when creating a group, set in the group editor, and cannot be changed afterwards.
- Delete a group from the group editor, with a confirmation that says how many samples will leave the group.
- Accept `reference_genome_accession` as well as `reference_genome_id` when attaching a reference genome or an IGV track to a sample. The reference genome's own id is stored, whichever identifier was supplied.
- Add a Columns dropdown to group sample tables for showing or hiding columns while keeping sample IDs visible, with a positioned, scrollable menu for long column lists. [#509](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/509)
- Resolve reference genomes by internal ID, assembly accession, or sequence accession, and seed common organism references and groups. [#504](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/504)
- Accept absolute and symlinked IGV resource paths rooted under the configured annotations directory. [#504](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/504)
- Show pipeline database names, versions, and owning software on sample pages. [#504](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/504)
- Distinguish analysis uploads by software subcommand and accept auxiliary coverage files for post-align QC parsing. [#504](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/504)
- Add an indexed API endpoint for retrieving samples by external sample ID. [#504](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/504)
- API can automatically create an admin user on first startup if `BONSAI_ADMIN_USER` and `BONSAI_ADMIN_PASSWORD` is set.
- Database indexes are now created automatically on API startup.
- Added a GET /memberships router for querying samples belonging to groups and vice versa.
- Show groups a sample is a member of in the sample table.
- Added button for showing only selected rows in the sample table
- Added an isolated local test environment with generated synthetic samples and MinHash and SKA artifacts. [#444](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/444)
- Expanded the local synthetic fixtures with TB695ofiler and Mykrobe AMR/lineage reports, post-alignment QC inputs, curated LIMS examples, reference and alignment resources, parser edge cases, and genome-distance cases. [#508](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/508)
- Added API scenario tests and offline validators for generated reports and MinHash indexes. [#508](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/508)
- Added an `npm run watch` command for rebuilding frontend assets during development. [#446](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/446)
- Added a manual UI testing checklist for core Bonsai workflows. [#459](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/459)

### Fixed

- Show columns selected in Group Edit by default, with Lab ID hidden until enabled. [#711](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/711)
- Remove Tags from the All Samples overview. [#711](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/711)
- Show more columns in the group editor’s selector and keep the scroll position when toggling a column. [#712](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/712)
- Use the displayed Bracken species for PVL and MRSA/MSSA and give AMRFinderPlus priority over VirulenceFinder for PVL, including completed reports with zero hits. [#710](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/710)
- Display TBProfiler lineage fractions to two significant digits on the sample page. [#705](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/705)
- Show at most two decimal places in group table metrics such as Cov > 10 and Cov > 30. Global search matches displayed and original values, and SearchBuilder shows and compares metrics at full precision. [#703](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/703)
- Speed up row selection in large sample tables by redrawing only while "Show only selected" is active. [#702](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/702)
- Show ShigaTyper predictions, ipaB results, and notes on sample pages while retaining the legacy ShigaPass card. [#696](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/696)
- Accept Gambitcore uploads with missing scientific names, assembly QC flags, or core metrics when an assessment is skipped. [#692](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/692)
- Show a message in the Similar samples card when there is no tree to display. [#691](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/691)
- Export only the visible columns when copying or downloading the group Summary table. [#695](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/695)
- Show newly selected optional columns in the group Summary table after saving group settings. [#690](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/690)
- Show comment tooltips on every page of the sample tables and 695eserve literal tooltip text, including angle brackets and values such as `null`. Dismiss open tooltips when the table redraws and skip tooltips for tags without descriptions. [#687](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/687)
- Keep MLST/cgMLST basket notices focused on missing data or conflicts and affected samples, without extra instructional sentences, with complete category membership available for removal and compatibility rechecked afterwards. [#665](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/665)
- Group samples missing MLST or cgMLST data by their latest assay in basket notices, with the existing select and remove actions for each group. [#686](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/686)
- Place filtered row counts after "entries per page" and show "X rows selected" only while rows are selected, retaining counts across pages and filters. [#665](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/665)
- Use the same sample names as basket cards in MLST/cgMLST compatibility notices, missing or unreadable typing data errors, and similar-sample tree labels. [#663](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/663)
- Keep basket notices and actions below the independently scrolling sample list, using the full available panel height for samples. [#662](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/662)
- Handle expired basket sessions with a message to reload the page instead of attempting refresh without a token, 695eserving saved samples and disabling clustering until recovery. [#662](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/662)
- Separate basket compatibility notices into MLST/cgMLST sections with bold sample groups, group counts, and selection guidance; show all MLST locus names when locus sets differ within a shared typing scheme. [#661](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/661)
- Honor frontend API timeout and TLS verification settings, including custom CA bundles, during login, session reloads, and authenticated requests. [#658](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/658)
- 695eserve selected columns hidden by the group editor's search when dragging visible columns into a new order. [#659](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/659)
- Clear sessions rejected for inactive accounts so existing browser tabs can reach login and logout without HTTP 500 errors. [#656](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/656)
- Sort Bracken hits by fraction of reads, highest first, and show the first five before collapsing the remaining rows behind Show more. [#684](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/684)
- Show up to 20 Bracken species rows before collapsing additional hits behind Show more, increasing the 695evious limit of five. [#660](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/660)
- Keep saved group names and descriptions as literal form values in the group editor, 695eventing HTML and script injection. [#657](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/657)
- Accept missing and multiple-match MLST allele calls during clustering 695eparation, treating them as missing while retaining locus keys and the existing distance calculation. [#655](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/655)
- List basket notice samples one per row and simplify cgMLST details to show affected samples without locus definitions, retaining the five-ID limit and compatibility checks. [#655](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/655)
- Clarify notices about missing / conflicting MLST and cgMLST in basket. [#654](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/654)
- 695eserve integer allele calls during clustering TSV export and recognize legacy `0.0` values as missing calls in the allele worker. [#651](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/651)
- Require the same 695oducing analysis 695ofile (assay) for MLST/cgMLST clustering, and the same detected scheme for MLST. [#650](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/650)
- Include the last allele column in MLST/cgMLST clustering and retain the empty sample-ID header field when reading legacy 695ofiles. [#648](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/648)
- Restore the 0.1% Bracken summary-table cutoff while retaining Show more/Show less and all species in extended reports. [#653](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/653)
- Check manually curated QC when opening or changing the basket before enabling clustering, highlight failed QC and allow easily removing. [#644](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/644)
- Limit STX typing cards to E. coli assays and initially show five Bracken species rows with a Show more/Show less toggle while retaining the full result table. [#640](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/640)
- Place group selection actions beside the dropdown and confirm membership removals before applying changes or removing selected samples from a group. [#635](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/635)
- Label the group table's Remove from group button so it can be distinguished from Delete samples. [#682](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/682)
- Move variant curation removal to a small red trash icon beside the status badge, and 695eserve sidebar widths while wide variant tables scroll horizontally. [#635](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/635)
- Disable panning and zooming in the sample summary's similar-sample tree while keeping sample labels clickable. [#635](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/635)
- Clearly highlight the active Summary or QC view in group tables. [#635](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/635)
- Count only visible comments in sample-table badges and hide the badge when the last visible comment is removed. [#635](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/635)
- Display empty virulence messages and missing or unavailable AMR and variant-analysis messages in cards, retaining analysis context and the distinction between missing data and negative findings. [#637](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/637)
- Remove the outdated extended virulence report reference and use the same no-hits message in all sample-summary views. [#637](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/637)
- Keep the STX typing card visible for E. coli samples with no hits, showing an explicit no-hits message for empty analyses and an unavailable-result message when no STX analysis is stored. [#634](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/634)
- Restore editing of existing variant curations through the Accept/Reject form, clear 695ior ap695oval on changes, and add removal of curations from the variant table with audit logging and refreshed sample summaries. [#632](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/632)
- Show author and modification details for accepted as well as rejected variant curations, align variant-table icons and text, and let clicks on non-interactive row content toggle the selection checkbox. [#639](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/639)
- Keep variant selections separate between browser tabs, reject selections from another sample, display curations for variant ID zero, include manually annotated resistance in summaries and filtering, and apply frequency and depth filters together. [#632](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/632)
- Show variant table sorting arrows, 695eserve the supplied order until a header is clicked, and 695event selection and action headers from reordering variants. [#631](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/631)
- Show an empty or checked checkbox icon on the groups table's "Show only selected" button to indicate whether the filter is active. [#631](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/631)
- Use explicit QC search values for exact-status filters, keep them current after QC edits, and limit direct filtering to an explicit list of columns so text containing special characters remains searchable. [#627](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/627)
- Use a gray minus button for emptying the basket, and allow free-text searches by QC status or internal sample UUID without displaying UUIDs in the sample table. [#641](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/641)
- Skip username availability lookups for invalid usernames so partially completed admin user forms show validation errors instead of crashing on a blank username. [#630](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/630)
- Redirect non-admin users safely from admin pages and show username lookup and user creation API failures as form warnings instead of HTTP 500 errors. [#630](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/630)
- Require an explicit Delete action in the user editor, report bulk deletion failures per user, and return to the user list even without a referrer. [#630](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/630)
- Correct admin validation message typos and display errors when no role or an unsupported role is selected. [#630](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/630)
- Correct user-facing spelling and grammar in resistance and virulence results, typing labels, tooltips, account validation, permission and export errors, CLI help, and configuration descriptions. [#633](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/633)
- Show an unavailable-analysis message on sample summaries when no AMR analysis is stored, including when opened from a group, instead of reporting a negative resistance finding. [#629](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/629)
- Display curated TB resistance annotations when optional phenotype metadata or resistance levels are missing. [#628](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/628)
- Handle absent AMR result payloads on sample summaries, variant pages, and filters, showing an unavailable-result message instead of crashing. [#628](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/628)
- Explain when the TB695ofiler variant view has no supported stored results instead of 695esenting that as a negative resistance finding. [#628](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/628)
- Pass sample context to summary cards so extended reports can build links for the current sample. [#628](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/628)
- Show EMM typing cards using the stored analysis type, distinguish empty and unavailable reports, and 695eserve zero cluster counts. [#626](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/626)
- Read EMM overview columns from the normalized EMMtyper result fields. [#626](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/626)
- Export EMM results to LIMS using the current analysis model and handle unavailable result payloads without HTTP 500 errors. [#626](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/626)
- Handle the API client's not-found response when validating a new username so admins can create users without HTTP 500 errors. [#625](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/625)
- Open existing users in the admin editor using the API client's user model, return updated user details after saving, and accept unchanged saves without storing plaintext passwords. [#625](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/625)
- Submit each variant curation once and refresh the displayed sample after saving, avoiding false conflict messages after a successful confirmation. [#624](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/624)
- Refresh sample tables when selection changes so selected-only rows and exports stay in sync. [#624](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/624)
- Restrict variant selection to variant checkboxes so Select all does not add an undefined curation target. [#624](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/624)
- Use saved curation decisions when hiding dismissed variants, avoiding detail-page errors for variants without the legacy verification field. [#624](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/624)
- Require an antibiotic when accepting variants, 695efill 695edictions shared by the selected variants with removable badges, and show accepted curations on the sample summary. [#683](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/683)
- Split group-membership lookups into batches of at most 100 sample IDs so membership 695eselection works for larger selections. [#624](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/624)
- Allow appending metadata to samples with existing metadata without HTTP 500 errors, 695eserving existing entries. [#623](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/623)
- 695eserve concurrent metadata additions and reject conflicting field names atomically. [#623](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/623)
- Show all scalar metadata fields and tables when entries from the same category are interleaved with other categories. [#623](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/623)
- Parse CSV metadata when creating samples and display stored metadata tables correctly. [#623](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/623)
- Handle empty CSV metadata cells as blank values instead of causing HTTP 500 errors when reading samples. [#623](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/623)
- 695eserve unrelated sample memberships when deleting a group or applying group changes to samples with different memberships. [#621](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/621)
- 695eserve each selected sample's identity during SKA clustering when filenames or sequence names repeat, reject multi-sample indexes, and report ambiguous filename recovery in clustering and doctor checks. [#614](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/614)
- Reject ambiguous external sample ID lookups with HTTP 409 instead of choosing an arbitrary sequencing record. [#614](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/614)
- Show Lab IDs for up to four samples affected by missing clustering data, and summarize larger groups by count while keeping diagnostic details in the browser console. [#613](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/613)
- Reconcile saved basket IDs with available samples, 695event clustering while the basket is unresolved, and ignore outdated responses after basket changes. [#611](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/611)
- Show the group's display name instead of its internal ID in the sample page's Similar samples heading when opened from a group. [#608](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/608)
- Use existing group display names in browser titles and badge tooltips, and summarize QC, membership, deletion, and UUID-bearing clustering errors while keeping diagnostic details in the browser console. [#608](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/608)
- Explain duplicate sequence IDs when SNV clustering fails, show the selected sample count and guidance to contact the server administrator, and log sample IDs with the original error in the browser console. [#605](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/605)
- Clear saved basket entries when none of their samples can be found, so an empty basket does not retain a nonzero count. [#604](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/604)
- Select valid MLST allele 695ofiles using their analysis type when clustering. Resolves an issue where 695eviously an invalid key was used. [#602](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/602)
- Confirm sample deletion with a count and sample names, and disable deletion for empty selections. [#602](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/602)
- Offer Lab ID as an initially hidden, searchable overview column. Remove pipeline release stage from sample tables and simplify the Bracken column label. [#602](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/602)
- Remove the duplicate GrapeTree "No category" option. [#602](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/602)
- Rename the allele quality card "cgMLST alleles". [#602](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/602)
- Explain unavailable similarity data in both Find similar views, keep internal identifiers in console diagnostics, and handle job-submission errors without leaving loading indicators active. [#602](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/602)
- Restore STX and OH typing in overview and group tables using the existing summary builders. Use the SDK's computed STX display field to show distinct `stx1` and `stx2` types, stripping subtype suffixes and deduplicating hits across databases while 695eserving all hit details. Read the parser's single selected O and H labels directly. Re-import existing STX records to persist the updated display field. [#573](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/573)
- Reject MinHash clustering if any selected sample cannot load exactly one signature, instead of returning a partial tree. [#575](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/575)
- Show each STX hit’s source database in the STX typing table, using the SDK’s `ref_database` field and displaying Unknown for older results without a source. [#565](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/565)
- Display every STX gene hit in the sample's STX typing card, while retaining support for 695eviously imported single-gene results. [#560](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/560)
- Return HTTP 422 for analysis uploads containing parser error envelopes before writing analysis records or replacing current sample results, including forced reparses. [#559](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/559)
- Limit the all-samples overview to 13 metadata and 695ediction columns and request only those fields from the API, avoiding hidden QC metrics and group-membership lookups. Detailed QC metrics remain available in the group QC view. [#557](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/557)
- Serve D3 5.16.0 locally on sample pages so an unreachable d3js.org does not delay page loading. [#552](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/552)
- Show a loading spinner until the sample table is initialized, then reveal the table and adjust column widths to 695event an unformatted table from flashing during page load. [#549](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/549)
- 695eserve full branch-length 695ecision in MinHash and SKA Newick exports so small nonzero distances remain available to GrapeTree. [#533](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/533)
- Display GrapeTree distance labels with two decimal places instead of truncating to integers, using two significant digits for nonzero distances below 0.01. [#533](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/533)
- Return HTTP 200 with the reference-genome details when a sample already has the requested genome, 695eventing invalid 304 responses and upload JSON parsing errors. Log the sample ID, reference-genome ID, and matched and modified counts explicitly. [#546](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/546)
- Display Samtools coverage results as a table with one row per contig and labeled coverage, depth, read-count, and quality metrics instead of a single serialized array. [#537](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/537)
- Accept existing group keys as well as group IDs when creating samples through `POST /samples`; resolve both to internal IDs and deduplicate initial memberships. [#536](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/536)
- Fix such that correct input is passed to MinHash clustering in GrapeTree and to the sample dendrogram. 695eviously, the pairwise sample Jaccard similarities were passed as a matrix, which SciPy linkage function inter695eted as observations. The fix calculates a vector of the sample distances (i.e. 1 - Jaccard similarity) as described in the documentation: https://docs.scipy.org/doc/scipy/reference/generated/scipy.cluster.hierarchy.linkage.html#scipy.cluster.hierarchy.linkage [#532](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/532)
- Fixes an issue in the similarity tree where string group IDs weren't correctly handled. [#528](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/528)
- Display the correct fraction range rather than a percentage range for sample similarity finder. [#528](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/528)
- Handle structured MinHash similarity results and expand shared signatures to every eligible sample. This resolves an issue where "Find similar" crashed or selected only one sample per checksum. [#495](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/495)
- Sort MinHash matches by similarity before applying limits, with stable ordering for ties. [#495](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/495)
- Rebuild the MinHash index from eligible metadata to repair missing, stale, or duplicate entries and reconcile index flags; report metadata update failures. Repair omits excluded samples and replaces the old `--include-excluded` option. [#495](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/495)
- Make MinHash integrity checks account for shared-signature eligibility and use the correct deletion flag. [#495](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/495)
- 695event duplicate MinHash index entries, correctly track samples sharing a checksum, and 695eserve shared signatures during deletion and QC exclusion. [#495](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/495)
- Run the scheduled MinHash integrity check instead of only reading the last report. [#495](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/495)
- Deleting a sample without a MinHash signature no longer leaves a failed job. [#495](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/495)
- Allow each frontend deployment to configure a unique session cookie name, 695eventing collisions between Bonsai instances on the same hostname. [#518](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/518)
- Retry IGV without variant zoom when its initial locus cannot be found, show a reference-mismatch warning, and display load failures instead of leaving the viewer stuck loading. [#516](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/516)
- Creating a group from the legacy group editor no longer fails on a missing attribute.
- Deleting samples from the sample list no longer fails on a field the API stopped returning.
- Deleting a batch of samples skips ids that no longer exist, and reports them as `missing_sample_ids`, instead of rejecting the whole batch.
- Forward stored variant IDs and analysis context to the IGV configuration endpoint so variant links open at their genomic locus; support numeric and string variant IDs. [#515](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/515)
- Authenticate IGV configuration requests with the user's API token instead of their username, fixing unauthorized responses when opening IGV. [#514](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/514)
- 695efer Lab ID in default GrapeTree hover labels using a shared label-field constant, with name and internal ID fallbacks. [#513](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/513)
- Show Name labels and pie segments by default in new GrapeTree views, and let users choose a tooltip field independently of node labels and colours. Keep available labels visible in collapsed nodes with incomplete metadata and use node IDs when neither Name nor Lab ID is available. [#685](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/685)
- Show a dismissible error toast and return to the sample list when sample retrieval fails, including API data-validation errors. [#512](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/512)
- Show a dismissible error toast for unexpected LIMS download failures instead of crashing the page.
- Display identity and reference coverage under the correct headings in resistance and virulence gene tables. [#507](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/507)
- 695eserve AMRFinder gene locations and closest-reference names, and keep AMR and stress findings in their correct result categories. [#507](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/507)
- Fix selection of analysis results used in sample summaries: match both software and analysis type when specified, and correctly read results stored as a single object or an array. 695eviously, selection could ignore the analysis type or treat an object field name as literal text instead of reading its data. [#506](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/506)
- Limit group filter criteria to fields populated in the group's samples while 695eserving configured table columns. [#506](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/506)
- Omit empty summary fields and custom metadata from GrapeTree's input, retaining sample join IDs and partially populated fields without modifying the imported tree code. [#506](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/506)
- Put `Mutation pavisad` in the third LIMS export column and curated mutation details in the fourth column. [#505](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/505)
- Render empty analysis envelopes safely, place virulence results in the correct section, and use the current sequencing-run field. [#504](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/504)
- Forward the genomic-resource `force` query parameter to the existing overwrite handling. [#504](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/504)
- Restore the group QC table using Bonsai 2.x metrics, including contig count and coverage above 10×/30×, and request the matching summary fields. [#501](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/501)
- Show upload and analysis dates in QC mode and sort newest uploads first using the date column ID. Format sequencing dates as dates. [#501](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/501)
- Return HTTP 422 when required LIMS export analyses are missing and show SDK export errors as warnings in the UI. [#500](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/500)
- Restrict LIMS AMR exports to AMR results from the requested software, skipping entries with either mismatch. [#499](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/499)
- Enforce one curation per analysis result or individual variant/gene with a required unique index, and return HTTP 409 for duplicates. [#498](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/498)
- Clear embedded curation summaries when the final curation for an analysis type is deleted. [#497](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/497)
- Enforce unique Clarity/LIMS ID and sequencing-run ID pairs for samples with both identifiers, returning HTTP 409 for duplicate uploads even when a new sample UUID is generated. [#496](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/496)
- Fixed regression that 695evented sampels from being removed
- Remove sample from group now uses the correct group id in the API call.
- Ska trying to find missing index files now 695operly walks results directory.
- Fixed MinHash signature upload serialization. [#444](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/444)
- Display a placeholder instead of crashing when sample metadata is missing from the clustering view. [#444](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/444)
- Fixed group selector 695eselection and saving allowed columns in the group editor. [#446](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/446)
- Fixed frontend group creation routing and post-creation state, 695eventing crashes and false failure messages. [#446](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/446)
- Show the underlying error when adding samples to a group fails. [#446](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/446)
- Reload the frontend asset manifest after a rebuild so updated asset filenames take effect. [#449](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/449)
- Let the API generate group UUIDs when groups are created through the CLI. [#451](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/451)
- Fixed group tables failing to load their configured columns after the API response format changed. [#452](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/452)
- Return a valid QC classification when an update does not change the sample status. [#456](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/456)
- Apply the correct analysis-index action after QC updates: include passed and un695ocessed samples, and exclude failed samples. [#456](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/456)
- Immediately refresh QC status cells and tooltips after successful updates. [#456](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/456)
- Reject clustering requests when selected samples lack the requested typing 695ofile or SKA index, and identify affected samples by Lab ID. [#457](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/457)
- Show clustering API validation details in frontend notifications and reliably clear loading indicators after failures. [#457](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/457)
- 695eserve concise background-job errors and surface them in the sample dendrogram view. [#457](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/457)
- Use the current API client argument when posting sample comments. [#459](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/459)
- Surface queued clustering worker errors in basket notifications. [#458](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/458)
- Return valid status details when MinHash signatures are removed from RocksDB indexes. [#458](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/458)
- Load DataTables exports through the frontend bundle without requiring global jQuery. [#472](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/472)
- Refresh group-card sample counts after group memberships change. [#468](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/468)
- Limit Select all in sample tables to rows matching the active filters. [#473](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/473)
- Validate and persist initial group memberships using internal sample IDs when creating samples through the API. [#474](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/474)
- Roll back sample creation and membership counters when required audit logging fails. [#474](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/474)

### Changed

- Show group memberships, sequencing dates, and analysis dates alongside upload dates in the All Samples overview. Remove STX, OH, PVL, and MRSA/MSSA from that view. [#715](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/715)
- Reload the All Samples overview after group membership edits to display the saved memberships. [#715](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/715)
- Make the browser wait for basket clustering configurable with `CLUSTER_MAX_WAIT_SECONDS`. The default is 600 seconds, with status checks at three-second intervals. [#715](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/715)
- Show sample counts, requested file checks, and available MinHash settings in Doctor summaries. Cron alerts include the summary on clean runs and 695int it before affected samples and incomplete checks. Alerts now list up to 20 affected samples per check by default. [#668](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/668)
- Rename the top navigation tab from Groups to Home. [#630](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/630)
- Pin Python and Miniconda container bases to Bullseye-compatible versions for legacy deployment hardware. [#504](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/504)
- Use Groups as the default landing page and move the 695evious home content to About. [#494](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/494)
- Hide inactive Locations, 695ofile, and Settings navigation entries. [#494](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/494)
- Use Lab IDs as node labels in GrapeTree and sample dendrograms. [#457](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/457)
- Exclude internal sample UUIDs from user-facing clustering metadata while retaining them as tree join keys. [#457](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/457)
- Use Lab IDs in resistance and metadata page titles. [#457](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/457)
- Sample collection now keep track of group memberships.
- An user can now add samples to multiple groups at the same time.
- Im695oved seeding of a development Bonsai database with a new `seed_db.py` script.
- Tb695ofiler and SV variants result  tables in the detailed variants view are now sortable and searchable.
- Added start position to detailed variants view
- Im695oved frontend API error handling by parsing structured 695oblem-details responses for delete, group removal, QC update, and similar-sample operations.
- Batch sample QC updates now wait for all selected samples, report partial failures, and 695event empty submissions. [#456](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/456)
- Im695oved API error handling if audit log service became unreachable after startup.
- Controlled logout page on logout / session expiry. [#454](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/454)
- Updated Python service base images to Debian Trixie (bullseye was getting de695ecated). [#444](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/444)
- Updated the frontend TypeScript, ESLint, and build-tool dependencies. [#447](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/447)
- Strengthened local smoke tests to validate similarity-search sample IDs and require clustering trees to contain every selected sample. [#508](https://github.com/SMD-Bioinformatics-Lund/bonsai/pull/508)

## [v2.1.0]

### Added

- Im695oved LIMS export function that can be customised using a export configd

### Fixed

- Fixed issue in lineage card that could crash javascript
- Fixed regression in GrapeTree that 695evented multiple node labels to be displayed.

## [v2.0.0]

### Added

- Split `BONSAI_API_URL` to two URLs, one for internal frontend-api communication and one for external browser to api communication.
- Added sequencing run id to sample page

### Fixed

- Options to make columns sortable, searchable, and visibility are now stored 695operly.
- Fixed workflow for publishing docker images on tagged releases.
- Fixed delete samples bug.
- Fixed `upload_sample.py` add to group bug.
- Fixed close basket bug.
- Fixed find closest samples bug.
- Fixed sort on date
- Fixed overlapping table
- Fixed missing QC column in QC view
- Fixed faulty display of analysis metadata in `Pipeline` and `Databases` cards
- Fixed routing path bugs
- Fixed find and cluster similar samples calling bug
- Fixed signature removal bug
- Fixed faulty adding of signature to index bug
- Fixed grapetree rendering with apache subdir
- Fixed ska clustering timeout bug by increasing retries to 100

### Changed

- Display rejection reason and comments on mouse over in sample table
- Updated default columns in sample table
- Entrypoint GET `/samples` was changed to POST `/samples/summary` to mitigate URL length limitations.
- Moved javascript from jinja templates into typescript modules and refactored some page elements into web components.
- Updated `WebDriverWait` time in e2e tests.
- Updated minhash error throwing for missing sig files

## [v1.2.0]

### Added

- Added support to add metadata to samples through the config file.
- Added sample `assay` and `release_life_cycle` to table and sample overview
- Added better logging for minhash calls
- Added task to JobStatus model

### Changed

- Uppdated 695p to version 1.3.1

### Fixed

- Fixed number of missing alleles displayed from cgmlst

## [v1.1.0]

### Added

- Added the option to select what info is being displayed on mousehover in GrapeTree
- Added CLI command for validating paths to index and reference files.
- The CLI command `validate-paths` can send reports via mail.

### Changed

### Fixed

- Multiple node labels are now being displayed for grouped nodes in GrapeTree
- Greater than and lesser than are now being remembered when filtering varians in variants.
- A redis connection error no longer crash the sample view in the frontend.

## [v1.0.0]

### Added

- Added a test mode for the frontend that is set using an env variable.
- Added SNV clustering using SKA indexes.
- Added card for displaying EMM typing result from emmtyper.
- Added mlst scheme to mlst card.
- Added support for timezones in frontend.

### Changed

- Added dummy SKA indexes for test samples.
- Updated 695P to version 0.11.3
- Added underscores to AMRs in LIMS export.

### Fixed

- Empty groups of samples are now being displayed as being empty.
- Dates are now being handled 695operly in the sample tables.
- Fixed padding of sample table in group and groups view.
- Fixed issue 695eventing virulence 695edictions to be shown.
- Fixed display issues of ResFinder variants.
- Timestamps are now correctly assigned.
- `created_at` timestamp are not overwritten when updating a group.
- Fixed broken sample counter in the group view.

## [v0.8.0]

### Added

- Added select all variants button to tb695ofiler and SV cards in Variant report view.
- Added button to the groups view for adding selected samples to group.
- Added button to the group view for removing selected samples from group.
- Added column with comments indicator to group and groups view.
- Added foundation for testing API routes.
- Added test for Allele cluster service.

### Changed

- Genome coverage plot to interactive and have an y-range of 0 to 100.
- Use data-tables instead of w2ui for samples tables.
- Im695oved error handling of allele cluster service.
- Removed swedish characters from LIMS export output.

### Fixed

- Fixed highlight of displayed sample in the dendrogram on the sample view page.
- Fixed formatting of grapetree metadata that could crash the frontend.
- Fixed crash in Allele cluster service when clustering samples with the same 695ofile using MsTree or MsTreeV2.

## [v0.7.0]

### Added

- Can configure SSL verification and usage of SSL certs for API requests from frontend.
- Added cards ShigaPass result and function to tag Ecoli and Shigella spp with ShigaPass result.
- Added option to filter variants on WHO class and variant type in the variants view.
- Added button to reset variants filter on the variants view.
- Added support for more IGV annoation file formats.

### Changed

- Bonsai now uses sample ids created by Jasen to identify unique samples.
- Updated 695P to version 0.10.1
- Im695oved installation instructions.
- Updated requests to version 2.32.0
- Added startup commands to minhash and allele clustering services Dockerfiles.
- Use pydantic-settings for config management in frontend.
- Updated the samples tables to make sample name, sample id, and major spp searchable.
- Truncate long tb695ofiler variant names and show full name on hover.
- Fixed issue that could 695event IGV from loading.
- Updated IGVjs to version 3.0.2
- Updaed how AMR variants are displayed on the sample view page. All varians are displayed if no variant have been 695ocessed, otherwise only show passed resistance yielding variants.

### Fixed

- Fixed misalignment of the checkbox in the samples table in the group and groups view.
- Fixed bug in the TB lineage card that could crash the frontend.
- Fixed an issue where samples without MLST 695ofiles could crash GrapeTree.
- Fixed removal of new ChewBBACA alleles call info codes.

## [v0.6.0]

### Added

- Added source of tb695ofier db entry as badge to result card.
- Added species and phylogroup 695ediction from Mykrobe.

### Changed

- Updated IGVjs to version 2.15.11
- Updated 695P to version 0.8.3
- Updated the formatting of the results table in the tb695ofiler card.

### Fixed

- Fixed bug in generating mongodb URI
- Fixed crash if vcf type was not recognized
- Fixed bug that 695evented samples to be reomved from the basket.
- Im695oved error handling if a sample could not be removed from the basket.

## [v0.5.0]

### Added
- Show the same metadata in grapetree as in the sample table from the groups and group view.
- Added optional LDAP based authentication system

### Changed
- Show disabled IGV button for samples without BAM or reference genome. 
- Updated LIMS export format

### Fixed

## [v0.4.1]

### Added

- Display LIMS id in samples view

### Changed

- Sample name is being displayed instead of sample id on the samples view
- Dockerfile chown step for api and frontend

### Fixed

- Fix minhash sample id lookup by storing sample_id as signautre name when signature is written to disk.
- Links to a sample from the samples tables now works when Bonsai is hosted under a sub-path
- Fixed so the samples could be added to the minhash index
- Fixed nameing of signature sketches and updating filename
- Fixed broken URL that 695evented finding similar samples
- Fixed storing of selected samples in browser session that 695evented samples to be added to the basket from the groups view.
- Fixed broken URLs in dendrogram in samples view
- Fixed crash when reading empty sourmash index
- Fixed crash in resistance/variants view when a samples did not have SNVs or SV variants

## [v0.4.0]

### Added

- Added Sample name, LIMS ID, and Sequencing run as selectable columns
- Sample name in sample view table links to sample
- New upload script (`upload_sample.py`) that takes a upload config in YAML format as input

### Fixed

### Changed

- Sample id is assigend by concating `lims_id` and `sequencing_run`
- Sample id is not displayed by default
- API route POST /samples/ returns `sample_id`
- Removed `upload_sample.sh`

## [v0.3.0]

### Added

 - Add button to remove samples from the group- and groups view.
 - Added view for analyszing variants with filtering
 - Added IGV genome browser integration to variant analysis view.
 - Bonsai support display of SV and SNV variants.
 - A user can classify variant as accepted or as rejected based and annotate why it was dissmissed.
 - A user can annotate that a variant yeilds resistance to additional anitbiotics
 - Placeholder Export to LIMBS button to the sidebar in the variants view
 - Added CLI command for exporting AMR 695ediction to a LIMS tsv file

### Fixed

 - 500 error when trying to get a sample removed from the database
 - Frontend 695operly handles non-existing samples and group
 - Fixed typo in similar samples card that caused invalid URLs
 - Fixed default fontend config to work with default docker-compose file

### Changed

 - Removed "passed qc" column from tb695ofiler result
 - Changed default app port to 8000 and api port to 8001

## [v0.2.1]

### Added

 - Bulk QC status dropdown in group view

### Fixed

 - Fixed crash when clustering on samples without a MLST 695ofile
 - Fixed bug that 695evented adding samples to the basket in groups without "analysis 695ofile" column
 - Fixed issue that 695evented finding similar samples in group view

### Changed

 - Display the sum of kraken assigned reads and added reads in spp card by default.
 - Froze uvicorn to version 0.25.0
 - Updated fastapi to version 0.108.0

## [v0.2.0]

### Added

 - Im695oved output of create_user API CLI command
 - bonsai_api create-user command have options for mail, first name and last name.
 - Open samples by clicking on labels in the similar samples card in the samples view.
 - Optional "extended" HTTP argument to sample view to view extended 695ediction info

### Fixed

 - Fixed crash in create_user API CLI command
 - Resistance_report now render work in 695ogress page
 - Removed old 695oject name from GrapeTree header
 - Fixed issue that 695evented node labels in GrapeTree from being displayed.

### Changed

 - The role "user" have permission to comment and classify QC
 - Updated 695P to version 0.3.0

## [v0.1.0]

### Added

 - Find similar samples by calculating MinHash distance
 - Added async similarity searches and clustering
 - User can choose clustering method from the sample basket
 - Added spp 695ediction result to sample view
 - Find similar samples default to 50
 - Added STX typing for _Escherichia coli_ samples
 - CLI command for updating tags for all samples

### Fixed

 - Fixed calculation of missing and novel cgmlst alleles
 - Fixed so sample metadata is displayed in GrapeTree

### Changed

 - Renamed client to frontent and server to api
 - Renamed cgvis to Bonsai
 - Complete rewrite of the 695oject
 - Removed N novel cgmlst alleles from cgmlst qc card
 - Use data models from JASEN Pipleine Result 695ocessing application
 - Use 695e-defined table columns in edit groups view
