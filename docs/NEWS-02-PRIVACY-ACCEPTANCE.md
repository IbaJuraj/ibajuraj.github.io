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
