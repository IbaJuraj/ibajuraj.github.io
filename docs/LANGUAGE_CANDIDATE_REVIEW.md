# 14-language website activation

Owner authorized publishing eight additional website UI languages (es, fr, hr, it, nl, pt-BR, ro, ru) with the existing public English privacy text as an explicit fallback. The six existing legal language versions remain unchanged. Eight localized notices explain the English fallback; the English legal body is marked as English. The unapproved legal drafts and their original reference are preserved under tools/language-review and excluded from the Pages artifact.

The UI and auxiliary dictionaries were reviewed contextually for comprehensibility, support and form terminology, agreement and natural phrasing. This is AI-assisted editorial review, not independent native-speaker or legal certification. The website's language selector does not imply each iOS app supports all fourteen languages. Telegram release announcements remain in Slovak; support accepts messages in any language.

The public language profile and allowlist are updated together with the actual browser runtime and tests. The browser test uses the real runtime and privacy files with synthetic catalog metadata only; it checks language routing, layout, auxiliary pages and exact privacy paragraphs/links. No Apple writes or Telegram announcements are part of activation.

Exact mapping is retained; pt maps to pt-BR and the Brazilian storefront. The published ASC observation on 16 December (run 49926911690, job 153880060511) found all fourteen localization rows for Calculator, six for Wallet, and Slovak only for Deadline Guardian and Lex Drive. This proves presence, not completeness, storefront availability, or approval of all translated metadata/media. Missing exact data must not be presented as verified. Existing catalog refresh and PR29 flags are retained.
