# Multi-app release announcements

Editorial policy: use the same compact Slovak App Store What's New for the web and Telegram. Prefer 4–7 short bullets (fewer for small releases); no app title/version, introductory marketing text, internal build/revision or test results. The bot adds the title and version; the message body is kept verbatim.

Initial suppression floors for newly added apps are taken from the public Slovak storefront cache at 09c51b199e605dc7c13824f3916a00ab8b67772b. These are not Telegram delivery receipts. Existing Strážca Termínov state is unchanged.

Before merging, independently confirm the current public version/date for all four apps, verify the existing Strážca state is still current and pending is null, and verify CI. If a baseline has changed, reconcile explicitly; do not auto-seed from a later cache. Never clear a pending reservation without checking actual delivery. No new bot, secrets or channel required. A Slovak storefront response can contain fallback language text; verify the App Store Slovak metadata at release. The connector does not guarantee language provenance. No production message is sent by preview.

Deployment: merge only after approval and CI. The existing portal-pages workflow updates and deploys the catalog before Telegram publication. Existing public-publishing variable remains unchanged. Observe first scheduled run and verify actual Calculator 1.15.0 on the public store, web and Telegram when released.
