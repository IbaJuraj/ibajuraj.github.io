# IbaJuraj Apps — Web Design Standard 1.0

Scope: public portal, app details, news, support, privacy, error page, invite, shared card and Standard redirect. This document governs web design only; it does not change IbaJuraj Application Standard or publication editorial limits.

## Layout
- One responsive website, based on viewport width in CSS pixels, not device identification.
- Shared centered container: maximum 1120 px; gutters 20 px desktop, 14 px at <=960 px.
- Header, footer, main sections, FAQ, product cards, privacy cards and legal controls share left/right edges. Nested sections align to their parent.
- Long prose uses a readable measure up to 76ch inside a full-width section. Focused invite/card/redirect pages may use a centered card up to 620 px.
- Standard section spacing 24 px desktop / 16 px mobile (half on either side). Hero, focused pages and card margins may have intentional extra space.
- Card padding 24/16 px desktop/mobile, gap 12 px, radius 20 px. Nested disclosure rows may be compact.
- Controls nominal minimum height 48 px, touch target at least 44 px, radius 12 px. Selects retain native keyboard and assistive semantics; custom styling must not hide focus.
- No unintended horizontal overflow; galleries may scroll horizontally without clipping access to images.

## Consistency
- Shared color, spacing, size and layout CSS custom properties in style.css; language controls consume the same tokens.
- Automatic light/dark with explicit persisted choice; auxiliary pages honor the same preference where possible without changing deep-link behavior.
- Do not truncate legally necessary text, release notes, or translated labels to make layout fit.
- Preserve all URLs, support form action, privacy anchors, language selection and verified metadata provenance.
- No production credentials in browser assets.

## Acceptance
- Browser widths: 320, 390, 430, 768, 1024, 1280, 1440, 1920, 2560, 3840 CSS px; both system color schemes; test live resize and all six portal locales.
- Assert shared geometry, minimum control dimensions, no overflow, FAQ and legal disclosures, gallery behavior, email width when device hidden, appearance persistence.
- Test Safari on Mac and actual iPhone separately; Chromium/WebKit emulation does not prove physical-device acceptance.
- Run website, portal and Telegram regression CI before merge. A failed gate holds production. Do not confuse a design revision with release authorization.
