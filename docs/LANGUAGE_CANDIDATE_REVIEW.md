# 14-language candidate – review boundary

The existing six public languages remain enabled. The other eight have corrected UI and auxiliary drafts and privacy drafts (derived from PR #22's Slovak privacy proposal, not the current approved production wording). These drafts are excluded from the Pages artifact by the existing allowlist. No translation or privacy approval is asserted. Existing public privacy documents are intentionally unchanged; their full review remains open.

`tools/language-candidate.json` records proposed storefronts and exact ASC locales. The candidate browser test projects all fourteen languages in intercepted local test responses only; it tests real rendering, exact synthetic metadata, Slovak fallback, auxiliary links and mobile/desktop geometry. No Apple, Telegram, GitHub or external provider calls occur in that test. No production config, catalog, ledger, scheduler or production workflow change is included.

Before enabling the new languages: confirm the privacy source and translation/legal review, verify exact storefront/ASC availability with the existing read-only mechanism, then explicitly approve a coordinated activation updating the live profile, auxiliary projection, staging allowlist and corresponding tests. The candidate mapping and synthetic success do not establish live locale availability. Do not merge this draft as a production activation.
