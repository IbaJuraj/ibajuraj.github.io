# NEWS-02 — independent ASC app-info acceptance contract

Status: review only; Privacy A2 and activation of eight pending languages remain HOLD. No real ASC reads performed for the new app-info endpoints in this change.

## Evidence and gate

- Exact published iOS version and public Slovak release stamp are verified before metadata selection. A distinct uniquely published appInfos resource supplies exact locale names/subtitles; draft states are excluded. Name/subtitle data is not inferred from notes or translated. Only names for currently verified active version localizations can enter the candidate. Missing names use the existing safe display fallback; no claim that fallback is an exact ASC name.
- The new read-only evidence partition must include appInfoRead=true, appInfoNames and appInfoMissingNames, disjoint and covering verified version locales. Missing evidence is HOLD. A valid read with missing names is explicitly PARTIAL coverage, not a fully localized title PASS. The report emits only counts/codes, not title/subtitle text or provider identifiers. Existing media, release, approval and filesystem boundary checks remain mandatory. Pending web locale inventory is observational only; no pending content published.
- The committed main-only manual ASC acceptance workflow remains unchanged: explicit confirm, exact reviewed main SHA and all five repository variables false; environment credentials are limited to the read step; permissions contents:read; local candidate only; no artifact upload, Telegram or Pages deployment. Do not execute draft code with real credentials or weaken the main-only gate. Current six-language production workflow does not yet include this adapter. A live read of new endpoints requires an independently reviewed, separately approved main candidate.
- Candidate testing: mocked public release + published app-info, missing/duplicate/draft/invalid responses, evidence omission and invalid partitions, exact candidate name/subtitle validation, privacy-safe diagnostics, existing gallery and language boundaries. The previous M1 PASS is historical; fresh exact-source CI required after this change.

## Parallel path

1. Complete offline validation in existing PR #22 without changing production or activating languages.
2. If Privacy A2 remains HOLD, extract a separately reviewed minimal app-info/acceptance/UI candidate against current main with unchanged six-language registry, no pending policy/dictionaries, no production flags or workflow write changes. Review its dependency closure and fresh CI before seeking explicit merge approval. This is a proposed separation, not yet an independent merged/released candidate.
3. Run the existing owner-confirmed exact-main read-only workflow after approval of that candidate. Assess actual app-info coverage, current galleries and release stamps. Only after independent acceptance and explicit release approval may a one-time production synchronization be considered. Remaining eight languages and 48 additional calculator screenshots require actual ASC availability and privacy/translation approval.
