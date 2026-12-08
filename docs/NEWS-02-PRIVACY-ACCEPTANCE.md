# NEWS-02 privacy acceptance — evidence checklist

Status: HOLD for final legal/content acceptance; not a legal certification. Public policy remains the current factual draft. Review against GDPR Articles 12–13, 15–22, 28, 44–49 and Apple App Review Guidelines 5.1.1. Do not infer legal grounds or retention from CI, planned features, or a provider's generic policy.

| Area | Evidence required | Owner |
|---|---|---|
| Website support | Actual Formspree validation/routing, optional email, recipient and processor agreement, applicable transfer safeguards, retention/deletion incl. notifications and backups | Web |
| Website hosting | GitHub service role, actual request logging and applicable transfer safeguards; language/theme localStorage and no advertising tracking verified by code review | Web |
| Reports API | Published client and production endpoint/flags, exact fields, security identifiers/App Attest, D1/logs/backups and Telegram retention/deletion/access; distinguish legacy from planned R12 | Lex Drive/Reports API |
| Each iOS app | Actual released build's local/cloud data, optional features, third parties, export/delete paths; verify App Store Privacy Labels against actual collection and third-party processing | App owner |
| Controller | Verify contact channel, legal bases per purpose, necessity, data subjects' rights, relevant international-transfer mechanism and access to safeguards | Owner |

Consolidation rule: retain per-app distinctions, especially local-only vs iCloud and lock/biometric functions. Move shared explanations only when the underlying fact is confirmed for each named app. Do not remove material information merely to shorten a page. Optional email remains optional for every form type; a response requires contact details. Test one synthetic submission after owner authorizes a live Formspree delivery test; verify real inbox, no automatic retry. No provider settings changed here.

## Owner evidence — 2 December 2026

- Formspree configuration and recovery delivery observed; user confirmed deletion of test. Normal first-pass delivery remains unverified (loopback test quarantined by Formshield). Recheck once on public domain, not repeated localhost sends. Archive ON, Gmail notification, free plan 30-day dashboard visibility only. Actual provider retention and backup deletion are not established. Sources: https://help.formspree.io/articles/account-management/account-limits and https://formspree.io/security/ (provider declares SCC reliance; no proof of account-specific agreement or lawful transfer assessment).
- Privacy web support disclosure updated in all six languages. Verify and document actual deletion practice for Formspree and Gmail, including inaccessible older records, applicable DPA, transfer mechanism and safeguards, and processor/subprocessor roles. Do not equate manual deletion of a test with verified permanent erasure. No new retention period imposed without owner agreement.
- Existing Lex Drive 14/30-day legacy claims are not independently validated by current R12 handoff; obtain exact published-version evidence from Reports owner before final sign-off. App-specific text retained pending that review. No claims of completed GDPR audit or production readiness.

## Evidence reconciliation — 2 December 2026, 10:30 CET

Candidate aa3f88edfe5fed33b3bb5d142b1683a1525b7ebd: owner media import 66/66, 23,557,082 bytes, 4 icons, 62 screenshots, 14 galleries, 16/16 local tests, clean working copy; GitHub PR #17 all 3 workflows SUCCESS (portal 46846298872, web 46846298864, Telegram 46846298893). Draft, no merge/deploy. These are technical acceptance results, not privacy certification.

### Public provider evidence

- Formspree account limits: https://help.formspree.io/articles/account-management/account-limits/ explicitly confirms older-than-30-day submissions are NOT deleted and become visible after upgrading. The archived July submission observed in owner dashboard is consistent with this. Free-plan retention and old-record erasure are therefore OPEN, not 30-day deletion. Ask provider for Article 28 DPA/SCC terms applicable to free plan, subprocessor list, duration in active systems and backups, exact deletion access for older submissions without upgrade, and whether turning archive OFF preserves spam recovery/notifications. Do not change settings until these answers are known; no paid upgrade assumed.
- https://formspree.io/security/ confirms US AWS hosting, encryption and claimed SCC reliance; not proof of binding account DPA or transfer assessment. https://formspree.io/legal/privacy-policy/ describes technical data and contact rights.
- Gmail: https://support.google.com/policies/answer/9581826 states consumer Gmail/Drive have no DPA; https://workspace.google.com/terms/workspace-personal-terms/ describes a distinct eligible Workspace Personal arrangement including DPA. Exact recipient account plan and applicable terms unverified. Confirm whether ordinary consumer Gmail or an applicable Workspace plan; if used as a processor, establish Art. 28 terms or evaluate alternative supported mailbox. No migration/subscription authorized. Google privacy information https://policies.google.com/privacy. No claim that Gmail is automatically unlawful or that a paid plan is mandatory.
- GitHub Pages documentation https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages confirms visitor IP logging/storage for security, not just Standard metadata lookups. Clarify role, retention and transfer safeguards; exact logs/contract unverified.
- GDPR https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng/ Art. 5, 13, 28, 44–49: document purpose, minimization, actual retention criteria, provider roles, applicable contracts and transfers; assess legitimate interest, rights request procedure and access to safeguards. No final legal approval.

### Public App Store privacy labels (read-only observation)

| App | Published version shown | Public declaration | Follow-up |
|---|---|---|---|
| Strážca Termínov | 1.62.0 | Data Not Collected | Compare exact released build, iCloud/CloudKit profile/sharing and network paths; not a finding of inconsistency by itself |
| Lex Drive | 1.25.0 | Data Not Linked to You; User Content / Customer Support / App Functionality | Verify actual report fields, identifiability and retention, endpoint/flags and any security identifiers with Reports owner |
| Kalkulačka 2v1 | 1.14.0 | Data Not Collected | Verify exact released speech/system integrations and outbound calls; upcoming build is not evidence |
| Peňaženka Kariet | 1.5.4 | Data Not Linked to You; User Content / Other User Content / App Functionality | Verify exact released cloud/sharing/import processing and access |

Sources: https://apps.apple.com/sk/app/str%C3%A1%C5%BEca-term%C3%ADnov/id6779741336 ; https://apps.apple.com/sk/app/lex-drive/id6794546464 ; https://apps.apple.com/sk/app/calculator-2-in-1/id6777232702 ; https://apps.apple.com/sk/app/pe%C5%88a%C5%BEenka-kariet/id6779166726 . Public labels are developer declarations, not Apple's independent verification. Apple guidance https://developer.apple.com/app-store/app-privacy-details/ and https://developer.apple.com/help/app-store-connect/manage-app-information/manage-app-privacy/ . Do not change ASC declarations until evidence from exact releases is reconciled. ReportsAPI/LexDrive handoffs describe 14/30-day contract and OFF/HOLD with production retention audit pending; no fresh live runtime performed here; not evidence of actual old/new production retention. Refer this verification to Reports owner, not parallel backend testing.

### Owner actions required

1. Ask Formspree support for DPA/SCC applicability, actual retention/deletion including old records and effect of archive OFF. Preserve current form and archive until response; no live resend.
2. Confirm exact Gmail plan/terms; propose dedicated support mailbox or another provider with applicable DPA only if needed. No new purchase assumed.
3. Approve an operational retention schedule (proposal: review active/spam/archive and Gmail at least weekly, delete resolved/unneeded messages promptly, keep necessary open communications and documented exceptions; deletion workflow for inaccessible records must be established first). This is a proposal, not current fact.
4. App owners supply released-build evidence, Reports owner supply production and legacy privacy evidence, then consolidate final public policy and compare labels.

Web copy now explicitly states GitHub Pages security IP logging and Formspree's no automatic 30-day erasure, frames minimal retention as aim rather than verified automated practice, links Google privacy policy, corrects Hungarian SCC terminology. No new retention commitment, provider configuration, App Store changes, or production operation. Final privacy HOLD remains. ASC cloud acceptance must remain independently gated; main-only manual workflow and production pause prerequisite; no secret exposure.

## 8 December 2026 — A2 release reconciliation (draft, final HOLD)

Exact base a02330ab9d3e396d9fc34d0a0a2cac9c74396e1b. Public App Store read-only observations, not Apple verification of actual processing:

| App | Observed version / declaration | Outstanding evidence |
|---|---|---|
| Lex Drive | 1.25.0, Data Not Linked to You / User Content / Customer Support / App Functionality | exact release client and legacy Reports production contract |
| Strážca Termínov | 1.62.0, Data Not Collected | released B152 source/runtime, iCloud, sharing, permissions, export/delete |
| Kalkulačka 2v1 | 1.15.0, Data Not Collected | signed binary/source provenance and runtime network/permissions |
| Peňaženka Kariet | 1.5.4, Data Not Linked to You / Other User Content / App Functionality | exact released build (B92 historical), import, cloud, sharing/access/revoke/delete |

Sources: https://apps.apple.com/sk/app/lex-drive/id6794546464 ; https://apps.apple.com/sk/app/str%C3%A1%C5%BEca-term%C3%ADnov/id6779741336 ; https://apps.apple.com/es/app/calculadora-2-en-1/id6777232702 (supersedes stale 1.14.0 snapshot); https://apps.apple.com/sk/app/pe%C5%88a%C5%BEenka-kariet/id6779166726 .

B66 R17 source ZIP SHA-256 38766d62fc135b8adc0d862c2b30d032d9d3da9eaa3d1191ee5368193a794736 rechecked, CRC PASS, project version 1.15.0/66. AppUpdatePolicy.swift creates HTTPS Apple lookup with app id, storefront country and entity=software; AppUpdateService.swift uses URLSession, automatic default on, local UserDefaults result/time, settings toggle and manual check. CalculatorRootView.swift and VoiceInputCoordinator.swift gate effective voice entry (entryVisible=false) despite compiled code and microphone/speech descriptions; runtime permissions and signed source-to-binary proof still OPEN. PrivacyInfo.xcprivacy empty collected types/tracking false, UserDefaults CA92.1. No calculation/history in explicit update query; Apple network metadata not independently measured. Candidate adds one factual paragraph in SK, CS, EN, DE, PL, HU; other privacy cards and labels unchanged. Source review, not runtime proof.

Reports owner evidence required: exact Lex 1.25.0 legacy production endpoint/version and payload incl. identifiers, security and consent; actual D1 fields/text presence, TTL/cleanup/backup/log retention and deletion; Telegram content/access/deletion, processors/transfers, receipt/ACK meaning. Current staging R12/App Attest evidence cannot establish legacy production behavior. Do not run live requests or alter backend. Existing 14/30-day claims remain unverified and block final acceptance.

Provider recheck: https://help.formspree.io/articles/account-management/account-limits confirms older submissions are not deleted after 30 days; https://formspree.io/security/ declares SCC reliance, not account-specific DPA or retention. https://support.google.com/policies/answer/9581826?hl=en confirms consumer Gmail lacks DPA; actual account/role/terms and alternative if necessary OPEN. https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages confirms security IP logging. Hosting retention/roles/transfers and controller legal bases/rights/retention operations OPEN. No duplicate provider outreach or settings changes.

Acceptance: one release-bound evidence response per app/Reports owner, account-specific provider evidence and controller review, actual retention/deletion process, compare labels under https://developer.apple.com/app-store/app-privacy-details/ , language review and existing CI. No ASC write, merge, production activation or legal certification. All five flags remain false per last verified gate/owner; current settings not independently readable.

Pre-commit static check: five locale JSON parse and exact single-paragraph semantic delta, HTML existing Calc card now three paragraphs and exact one-paragraph delta; CI/browser and native runtime NOT RUN at this point.

## 8 December 2026 — additional release-source findings (review only)

PR #21 prior exact head 30723263f068ce927dc55f85d247f0a4eb5a8a5c: website 48028093217, portal 48028093315 and Telegram 48028093181 SUCCESS. New policy delta adds two evidence-backed paragraphs in all six existing web languages: optional CloudKit public invitation records and hashed recipient email in Strážca; encoded (not encrypted) individual card links and recipient caution in Wallet. No new retention commitment, no label change, no live request.

- Strážca 1.62.0 B152 R56 source archive SHA256 c6a085f25bc4c80c12e1e8e9562a4e7f410959017b7ccdfa00cfe3711ae5d78f, prior source pin and CRC matched. CloudInvitationService uses publicCloudDatabase, clears normalizedEmail and inviteeName from serialized cloud payload and stores recipientHash; group/invitation metadata and inviter name may be present. Hashing is not necessarily anonymization. Public database does not establish unrestricted access. Production ACL, lifetime, backup/deletion, access by developer and data-label implications OPEN. Local calendar/attachment/backup and Apple update check source observations require further release-bound reconciliation. No signed runtime or production CloudKit proof.
- Wallet 1.5.4 B92 two source archives SHA256 6429841d579cd981e3453b69a40a6d856da40f3de4c54867a182c5e2deabc8bb and 656f970bb7eb3351e67907a6be9cc18a5d8017f4b969112d27dbdf2cc9fd5049. CRC valid; 115 Swift files identical incl. WalletCardTransferPayload (store/card names, card number, optional membership number, category/code type, Base64URL JSON fragment). Distinguish single-card link encoding from shared-wallet cloud encryption. Exact signed release mapping, recipient/runtime, cloud access/retention/deletion, label verification OPEN. Web fallback currently decodes locally and masks number; the encoded link itself is readable by its holder, and chosen messaging service may retain it.
- Reports owner documentation v38 unchanged in latest check. Exact released Lex source not found by targeted library title searches; not exhaustive. No unverified legacy retention changes. Controller/provider terms and operational retention/deletion OPEN. Final privacy HOLD. No production, ASC, ledger, credentials or provider settings changes.

Static pre-commit scope check: two added paragraphs per language (6/6 HTML/JSON reversible shape/semantic delta). Full CI on new head required.

## R1.2 — 8 December 2026: pending-language privacy drafts (not approved)

Stacked on A2 Draft #21 exact 30723263f068ce927dc55f85d247f0a4eb5a8a5c. Source: existing English privacy JSON Git blob 69056349989f11d522a02d6fa9483a1d1a5f084f. A2 exact-head CI 3/3 SUCCESS (website 48028093217, Telegram 48028093181, portal 48028093315). Not final legal acceptance.

Eight complete translation drafts: es, fr, hr, it, nl, pt-BR (file code pt), ro, ru. They translate the existing A2 candidate including its unresolved legacy statements; they do not establish the truth of those statements or authorize publication. Each file has review.status=draft, translationApproved=false, privacyApproved=false and exact English sourceBlob. The existing language validator checks schema/paragraph/list parity, nonempty copy, exact anchor markup and source freshness, rejects stale or invalid pending drafts, and rejects draft metadata on active languages. Negative tests cover blank/missing/extra copy, changed links, markup, English placeholder, malformed types, stale source and premature approval. Public stage allowlist, storefronts, runtime language projection, existing auxiliary copy, flags and registry unchanged; 6 active / 8 pending. No new validator or app registry. Browser tests for newly activated languages, legal/semantic reviewer acceptance, mapping/storefront approval, content retranslation if A2 changes, catalog/ASC exact locale and media acceptance for expanded profile, and separate production authorization remain OPEN. Draft is deliberately excluded from public artifacts, not a private repository; source claims are the existing public/candidate policy, no user data or secrets.

A2 source evidence inventory: direct project folders and three compact recovery manifest inventories checked (Strážca historical, Lex Drive historical, final batch incl. Wallet); exact B152 R56, B327 and B92 not found in those scopes. Not a complete search of all backups, not proof the sources do not exist. Do not substitute B151, B332 or Wallet B80/development versions. Obtain exact release evidence from owners; no repeat of ASC A3, live provider test, or changes to backend. Review pending translations against the final fact-checked policy, refresh source blob after any A2 change, and separately approve activation. No new retention commitments or live settings changes.


## R1.2 reconciliation after the A2 source additions

All eight draft dictionaries now include both additional source-backed paragraphs and point to exact English source blob af126d712e8029ad385d4558e755e11ccb7dd2a4 from A2 f90b080376d2cd9d1464ac5c4f11dcc4195d2977. All approvals remain false. Prior source identity above is historical. Structural readback: 8/8 reversible two-paragraph additions and exact links, 280 paragraph/item checks. Do not activate; final facts, translation and legal acceptance remain open. Preview preparation is isolated from runtime and publication.

### Isolated R1.2 integration rehearsal

Run `node tools/r12_language_rehearsal.cjs` and `PORTAL_BROWSER=webkit node tools/r12_language_rehearsal.cjs` on a clean committed candidate checkout with existing Playwright dependency/browsers. The rehearsal stages the unchanged public allowlist in a new temporary directory and intercepts all HTTP requests in a synthetic origin. Expanded browser/auxiliary projection, proposed storefronts and removal of obsolete support-language guidance exist in memory only. Draft metadata stripped only from intercepted responses, never committed. Test all 14 locales at 390 light and 1440 dark, auto/explicit preference, news/support/privacy, all four product pages, two auxiliary pages; simulated verified/stale/missing ASC text and galleries, no actual ASC or Formspree requests. Storefront proposals are not evidence of availability. Node syntax checked on identical local blob. Full browser execution is OPEN: connector can read files but local GitHub clone/DNS unavailable; stacked target does not trigger main-only portal CI. No workflow changes or dispatch. Final semantic/legal, real 14-language storefront/media inventory, production approval and signed app evidence remain HOLD.

### R1.2 exact-head rehearsal preflight

Review found that the existing runtime intentionally rewrites internal support URLs to preserve the selected language. Correct the expected DOM serialization only for these same-origin support links (all other link/text comparisons remain strict). Add synthetic valid and invalid invitation and card scenarios, masked display assertion, auxiliary storefront checks, exact 336 page visits per browser and no attempted non-GET requests. No runtime, configuration, publication workflow, provider or privacy text changes. Node syntax and 15/15 existing synthetic preparation assertions pass on the identical local script blob; full browser test NOT RUN because this environment blocks GitHub DNS and browser navigation (including intercepted synthetic navigation). Run on isolated Mac checkout, both Chromium and WebKit, no live submission or ASC access. No activation authorization; no change in privacy factual/legal HOLD.

### R1.2 Mac rehearsal R2: Chromium accepted, WebKit targeted retry

Owner-provided R2 report (Mac, Playwright 1.60.0, exact head 23bfb0f37309951e0d164c64b6420d7e11adff86, runner ec402f70a0288c175af1efade298c0041e50755f, source af126d712e8029ad385d4558e755e11ccb7dd2a4): all ten preliminary checks PASS, installs PASS, Chromium 336/336 visits PASS, blocked 56, no non-GET/Apple writes/form submission, activation false. WebKit failed at immediate image complete/natural dimension assertion (not a confirmed production defect). Tracked files unchanged, own temporary cleanup PASS. Prior Python 3.9 subprocess failure resolved by temporary Python 3.12 PATH; original Playwright 1.56.1 stalled on Node 26, R2 dependency 1.60.0 installed successfully. Do not repeat Chromium or all earlier gates for targeted diagnosis.

Test-only delta: generate actual PNGs (240x480, distinct content-hash paths by app/locale), replace immediate readiness assertion with bounded 15s exact DOM/image path/language/size/complete/visibility assertion plus failure diagnostics. No portal/runtime/config/privacy/publication workflow changes. Node syntax, 15/15 synthetic preparation checks and PNG decode/dimensions verified locally; real WebKit run OPEN. Preserve earlier Chromium evidence at its original head, do not mislabel it as a new-head run. Separate targeted WebKit report on new head; final review must account for the runner difference. Production HOLD, no ASC/form/Telegram operations or activation.
