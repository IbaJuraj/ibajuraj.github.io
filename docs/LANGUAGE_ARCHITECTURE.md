# IbaJuraj Language Architecture — milestone 1 candidate

Status: SOURCE / REVIEW ONLY. This is a proposed shared Application Standard requirement, not an approved change to other apps. The existing six public languages and eight pending profiles remain unchanged. No translation or privacy approval is inferred.

## One canonical configuration

`assets/appstore/config.json` is the authoritative web profile. A record specifies the URL-safe internal key, display name, exact ASC locale, Apple link language, independently approved storefront/proposal, BCP 47 web tag, formatting locale, direction (ltr/rtl), aliases, automatic label, status and mapping evidence. The existing internal key `pt` remains Brazilian Portuguese (`pt-BR`); a future `pt-pt` can select Portuguese Portugal independently. Region and script variants use a bounded language[-Script][-REGION] subset (for example zh-hant). No alias collision or case-insensitive duplicate ASC code is accepted. An existing alias must be deliberately reassigned if a new variant needs it. The ASC reader never uses browser fallback to infer an exact Apple localization.

`locales/<key>.json` and `locales/privacy-<key>.json` are per-locale source dictionaries. `locales/auxiliary-source.json` is the single private canonical auxiliary dictionary for invite/card pages, replacing the former split pending file and hand-edited JS dictionary. The public helper contains a generated active-only projection. Both i18n.js and link-i18n.js use the same generator-owned runtime and profile. The shared card has only Slovak safe initial markup, not its own language selector.

## Adding a language

1. Register a pending profile and proposed storefront in the canonical config. Add the complete UI, privacy and auxiliary translations. Verify actual ASC locale and provider support; a new web language does not imply a new app/UI/Apple localization or storefront.
2. Run `python3 tools/language_profile.py` for completeness and consistency. Pending source is not published. Resolve missing/stale text. RTL translations require actual native review, not only synthetic direction tests.
3. After explicit owner/legal/translation acceptance, update the one registry record to active and the existing derived storefront inventory; remove the corresponding pending proposal; replace the reviewed privacy draft metadata with accepted content. Record the exact activation identity and approval fields. Approval binds the SK policy, EN reference, locale policy/UI blobs, auxiliary content and entire profile (including aliases/direction/mapping). Never generate approval automatically.
4. Run `python3 tools/language_profile.py --write-projections`. The generator validates the approved sources, emits both runtime projections and the active-only auxiliary copy, and validates the result. It never writes registry approvals or contacts a provider. Commit the coherent candidate.
5. Run the existing integrated tests and private rehearsal. The public staging builder reads only validated committed source; draft auxiliary source, pending locale JSON and tools remain excluded. An exact-source read-only ASC acceptance and separately authorized production release follow.

No new language requires edits to individual pages or to the ASC reader. The registry intentionally has a reviewed resource ceiling of 80 entries. Raising it requires capacity review, not changing runtime logic.

## Locale behavior

Explicit preference > valid saved preference > browser language list > English. Registered exact key/tag/alias takes precedence; browser-style truncation is a UI fallback only. If a translation fetch fails, the whole page falls back to SK with SK language/direction, without mislabeling the content. Direction and hreflang are registry-driven. Use Intl.DateTimeFormat, Intl.NumberFormat and Intl.PluralRules through the shared runtime; application data, IDs, release versions, legal citations, invitation codes, barcode/card digits and form values are not localized or reformatted as machine values. Translation strings provide plural forms with an other fallback; do not build a phrase by concatenating language-dependent singular/plural suffixes. Use logical CSS and isolate direction-sensitive machine identifiers.

## Capacity / safety

Media capacity planning covers complete per-app/per-locale galleries and icons at the existing maximum of eight accepted gallery images, 5 MiB per image and 100 MiB processed-media cap per run. Worst-case plans at 30, 50 and 80 registered languages are synthetic budgets, not a claim that Apple supports all those locales or that a live export/Pages deployment will fit. Each planned batch contains complete galleries and fits the unchanged bound. Actual single-run budget overflow aborts before the candidate stage is persisted; do not publish partial media when the cap is exceeded. Executing multiple live batches and atomically reconciling their independently verified release stamps, total storage/Pages limits, freshness and hashes remains a separate future operational capability and approval. No increase to existing provider budgets or credential scopes is authorized here.

## Acceptance

- Registry structure, alias/ASC collision and unsafe path rejection.
- Disposable new variant registration, pending exclusion, exact simulated review pins, generated runtime and activation, tamper invalidation.
- Exact ASC text/name mapping with synthetic provider rows; no live Apple calls.
- Runtime preference, tag, RTL direction, date/number/currency/plural formatting; 30/50/80 profile and bounded media plan tests.
- Private full-page rehearsal using real candidate runtime plus synthetic pt-PT, Arabic, Hebrew and Traditional Chinese fixtures (not actual translations, not public approvals). Check both Chromium and WebKit, narrow and desktop viewports, app titles, galleries, privacy/support, invite/card payloads. Real production registry stays 6 active/8 pending.

## Proposed Application Standard adoption

The Standard owner should require the same model for all apps, including iOS String Catalog/localized resource inventories, dynamic menus, explicit locale and storefront mapping, localized formatting and plural handling, RTL logical layout, complete-translation checks and per-release screenshots/ASC validation. Each app owns its actual supported locale inventory and native test gates. App registry, Publication Validator and ASC adapter remain single logical authorities; no duplicate implementation in Developer or other projects. This proposal is not an edit of the currently released Standard or approval to mutate another project's code.
