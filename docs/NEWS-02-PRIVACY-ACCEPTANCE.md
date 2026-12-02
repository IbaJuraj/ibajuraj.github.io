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
