(() => {
  const APPEARANCE_KEY = "ibajuraj-appearance";
  let appearance = "auto";
  try { const saved = localStorage.getItem(APPEARANCE_KEY); if(["auto","light","dark"].includes(saved))appearance=saved; }catch(_){}
  const applyAppearance = () => {if(appearance==="auto")delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=appearance;};
  applyAppearance();
  // Public projection of assets/appstore/config.json; validated by language_profile.py.
  const LANGUAGE_PROFILE = {"sk":{"name":"Slovenčina","storefront":"sk","appleLanguage":"sk","autoLabel":"Automaticky","webTag":"sk","formatLocale":"sk","direction":"ltr","aliases":[]},"cs":{"name":"Čeština","storefront":"cz","appleLanguage":"cs","autoLabel":"Automaticky","webTag":"cs","formatLocale":"cs","direction":"ltr","aliases":["cz"]},"en":{"name":"English","storefront":"us","appleLanguage":"en","autoLabel":"Automatic","webTag":"en","formatLocale":"en-US","direction":"ltr","aliases":["en-US"]},"de":{"name":"Deutsch","storefront":"de","appleLanguage":"de","autoLabel":"Automatisch","webTag":"de","formatLocale":"de-DE","direction":"ltr","aliases":["de-DE"]},"pl":{"name":"Polski","storefront":"pl","appleLanguage":"pl","autoLabel":"Automatycznie","webTag":"pl","formatLocale":"pl","direction":"ltr","aliases":[]},"hu":{"name":"Magyar","storefront":"hu","appleLanguage":"hu","autoLabel":"Automatikus","webTag":"hu","formatLocale":"hu","direction":"ltr","aliases":[]}};
  const SUPPORTED = Object.fromEntries(Object.entries(LANGUAGE_PROFILE).map(([k,v])=>[k,v.name]));
  const SK_META = {
    siteTitle: "IbaJuraj Apps",
    siteDescription: "Praktické aplikácie na každý deň – pre termíny, právnu orientáciu, výpočty a vernostné karty.",
    privacyTitle: "Ochrana súkromia – IbaJuraj Apps",
    privacyDescription: "Zásady ochrany súkromia aplikácií a webu IbaJuraj Apps.",
    ogLocale: "sk_SK",
    languageLabel: "Jazyk",
    formSubject: "Nová správa z webu IbaJuraj Apps",
    sending: "Odosielam…",
    success: "Správa bola úspešne odoslaná. Ďakujeme.",
    error: "Správu sa nepodarilo odoslať. Skúste to, prosím, znova."
  };
  const STOREFRONT = Object.fromEntries(Object.entries(LANGUAGE_PROFILE).map(([k,v])=>[k,v.storefront]));
  const STORAGE_KEY = "ibajuraj-language";

  // BEGIN GENERATED LANGUAGE RUNTIME
  const tagKey = value => String(value ?? "").trim().toLowerCase().replace(/_/g,"-");
  const languageAliases = new Map();
  for(const [code,profile] of Object.entries(LANGUAGE_PROFILE)){
    for(const alias of [code,profile.webTag,...profile.aliases]){
      const key=tagKey(alias), prior=languageAliases.get(key);
      if(prior && prior!==code)throw new Error("Ambiguous language projection");
      languageAliases.set(key,code);
    }
  }
  const normalizeLanguage = value => {
    let candidate=tagKey(value);
    if(candidate.length>80||!/^[a-z]{2,3}(?:-[a-z0-9]{1,8}){0,6}$/.test(candidate))return null;
    while(candidate){
      if(languageAliases.has(candidate))return languageAliases.get(candidate);
      const boundary=candidate.lastIndexOf("-");
      if(boundary<0)break;
      candidate=candidate.slice(0,boundary);
    }
    return null;
  };
  const resolvePreference = (param,stored,browserLanguages) => {
    const preferenceValue=value=>value==="auto"?"auto":normalizeLanguage(value);
    const explicit=preferenceValue(param),saved=preferenceValue(stored);
    const preference=explicit||saved||"auto";
    const detected=Array.from(browserLanguages||[]).map(normalizeLanguage).find(Boolean)||"en";
    return {explicit,preference,language:preference==="auto"?detected:preference};
  };
  const profileFor = code => Object.hasOwn(LANGUAGE_PROFILE,code)?LANGUAGE_PROFILE[code]:LANGUAGE_PROFILE.sk;
  const applyLanguageMetadata = (root,code) => {
    const profile=profileFor(code);
    root.lang=profile.webTag;root.dir=profile.direction;
  };
  const localeFormat = (code,kind,value,options={}) => {
    const locale=profileFor(code).formatLocale;
    try{
      if(kind==="date"){
        const date=value instanceof Date?value:new Date(value);
        return Number.isFinite(date.getTime())?new Intl.DateTimeFormat(locale,options).format(date):"";
      }
      if(kind==="number")return Number.isFinite(value)?new Intl.NumberFormat(locale,options).format(value):"";
      if(kind==="plural")return Number.isFinite(value)?new Intl.PluralRules(locale,options).select(value):"other";
    }catch(_){return kind==="plural"?"other":"";}
    return "";
  };
  const pluralText = (code,count,forms,options={}) => {
    const category=localeFormat(code,"plural",count,options);
    const form=Object.hasOwn(forms||{},category)?forms[category]:forms?.other;
    return typeof form==="string"?form.replaceAll("{count}",localeFormat(code,"number",count)):"";
  };
  // END GENERATED LANGUAGE RUNTIME
  const isPrivacyPage = /privacy\.html$/i.test(window.location.pathname);
  const params = new URLSearchParams(window.location.search);
  let stored = null;
  try { stored=localStorage.getItem(STORAGE_KEY); } catch (_) {}
  const {explicit,preference,language}=resolvePreference(params.get("lang"),stored,navigator.languages||[navigator.language]);
  let currentLanguage=language;
  let localeLoaded = currentLanguage === "sk";
  let privacyLoaded = !isPrivacyPage || currentLanguage === "sk";
  let translationFallback = false;

  let locale = { meta: SK_META, strings: {} };
  let privacyLocale = null;

  const t = (source, fallback = source) => locale.strings?.[source] || fallback;
  const message = (key, fallback) => locale.meta?.[key] || fallback;

  window.IbaJurajI18n = {
    language: currentLanguage,
    t,
    message,
    supported: { ...SUPPORTED },
    storefronts: { ...STOREFRONT },
    appleLanguages: Object.fromEntries(Object.entries(LANGUAGE_PROFILE).map(([k,v])=>[k,v.appleLanguage])),
    formatDate: (value,options={dateStyle:"medium",timeZone:"UTC"})=>localeFormat(currentLanguage,"date",value,options),
    formatNumber: (value,options={})=>localeFormat(currentLanguage,"number",value,options),
    pluralCategory: (value,options={})=>localeFormat(currentLanguage,"plural",value,options),
    formatPlural: (value,forms,options={})=>pluralText(currentLanguage,value,forms,options)
  };

  const loadLocale = async () => {
    if (currentLanguage === "sk") return;
    try {
      const response = await fetch(`/locales/${currentLanguage}.json?v=portal3`, { cache: "no-store" });
      if (!response.ok) throw new Error("Locale request failed");
      const loaded = await response.json();
      if (!loaded || typeof loaded !== "object" || typeof loaded.strings !== "object") {
        throw new Error("Invalid locale");
      }
      locale = loaded;
      localeLoaded = true;
    } catch (_) {
      locale = { meta: SK_META, strings: {} };
      localeLoaded = false;
    }
  };

  const loadPrivacyLocale = async () => {
    if (!isPrivacyPage || currentLanguage === "sk") return;
    try {
      const response = await fetch(`/locales/privacy-${currentLanguage}.json?v=portal3`, { cache: "no-store" });
      if (!response.ok) throw new Error("Privacy locale request failed");
      const loaded = await response.json();
      if (!loaded || typeof loaded !== "object" || !loaded.cards || typeof loaded.cards !== "object" || Object.prototype.hasOwnProperty.call(loaded,"review")) {
        throw new Error("Invalid privacy locale");
      }
      privacyLocale = loaded;
      privacyLoaded = true;
    } catch (_) {
      privacyLocale = null;
      privacyLoaded = false;
    }
  };

  const preserveWhitespaceReplace = (node) => {
    const value = node.nodeValue;
    if (!value || !value.trim()) return;
    const trimmed = value.trim();
    const translated = locale.strings?.[trimmed];
    if (!translated || translated === trimmed) return;
    const leading = value.match(/^\s*/)?.[0] || "";
    const trailing = value.match(/\s*$/)?.[0] || "";
    node.nodeValue = `${leading}${translated}${trailing}`;
  };

  const shouldSkipNode = (node) => {
    const parent = node.parentElement;
    if (!parent) return true;
    return !!parent.closest("[data-fixed-language]") || ["SCRIPT", "STYLE", "CODE", "PRE"].includes(parent.tagName);
  };

  const translateTextNodes = () => {
    if (currentLanguage === "sk") return;
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) {
      if (!shouldSkipNode(walker.currentNode)) nodes.push(walker.currentNode);
    }
    nodes.forEach(preserveWhitespaceReplace);
  };

  const translateAttributes = () => {
    document.querySelectorAll("[placeholder], [aria-label], [title]").forEach((element) => {
      ["placeholder", "aria-label", "title"].forEach((attribute) => {
        if (element.closest("[data-fixed-language]") || !element.hasAttribute(attribute)) return;
        const value = element.getAttribute(attribute);
        const translated = locale.strings?.[String(value || "").trim()];
        if (translated) element.setAttribute(attribute, translated);
      });
    });
  };

  const translatePrivacyPage = () => {
    if (!isPrivacyPage || currentLanguage === "sk") return;
    const data = privacyLocale;
    if (!data) return;

    const hero = data.hero || {};
    const eyebrow = document.querySelector(".legal-hero .eyebrow");
    const title = document.querySelector(".legal-hero h1");
    const intro = document.querySelector(".legal-hero .legal-intro");
    const grid = document.querySelector(".legal-grid");
    const updated = document.querySelector(".legal-updated");

    if (eyebrow && hero.eyebrow) eyebrow.textContent = hero.eyebrow;
    if (title && hero.title) title.textContent = hero.title;
    if (intro && hero.intro) intro.textContent = hero.intro;
    if (grid && hero.gridLabel) grid.setAttribute("aria-label", hero.gridLabel);
    if (updated && hero.updated) updated.textContent = hero.updated;

    Object.entries(data.cards || {}).forEach(([id, cardData]) => {
      const card = document.getElementById(id);
      if (!card) return;

      const heading = card.querySelector("h2");
      if (heading && cardData.title) heading.textContent = cardData.title;

      const paragraphs = card.querySelectorAll("p");
      (cardData.paragraphs || []).forEach((html, index) => {
        if (paragraphs[index]) paragraphs[index].innerHTML = html;
      });

      const items = card.querySelectorAll("li");
      (cardData.items || []).forEach((html, index) => {
        if (items[index]) items[index].innerHTML = html;
      });
    });
  };

  const updateMetadata = () => {
    const info = locale.meta || SK_META;
    const isOtherPage = !isPrivacyPage && !["/","/index.html"].includes(window.location.pathname);
    const title = isOtherPage ? document.title : isPrivacyPage ? (info.privacyTitle || SK_META.privacyTitle) : (info.siteTitle || SK_META.siteTitle);
    const descriptionText = isOtherPage ? (document.querySelector('meta[name="description"]')?.content || "") : isPrivacyPage
      ? (info.privacyDescription || SK_META.privacyDescription)
      : (info.siteDescription || SK_META.siteDescription);

    applyLanguageMetadata(document.documentElement,currentLanguage);
    document.title = title;

    const description = document.querySelector('meta[name="description"]');
    if (description) description.content = descriptionText;
    const ogTitle = document.querySelector('meta[property="og:title"]');
    if (ogTitle) ogTitle.content = title;
    const ogDescription = document.querySelector('meta[property="og:description"]');
    if (ogDescription) ogDescription.content = descriptionText;
    const ogLocale = document.querySelector('meta[property="og:locale"]');
    if (ogLocale) ogLocale.content = info.ogLocale || SK_META.ogLocale;
  };

  // Storefront links are selected from actual public catalog records by portal.js.
  // Without a catalog the original Slovak links remain; never infer app availability from UI language.
  // The static notice is kept for no-JS and the current six-language public site.
  // Remove only entries that have actually become part of this artifact's profile.
  const updatePendingSupport = () => {
    const details = document.getElementById("additional-support-languages");
    if (!details) return;
    const entries = [...details.querySelectorAll("[data-support-language]")];
    if (!entries.some(n => Object.hasOwn(SUPPORTED,n.dataset.supportLanguage))) return;
    for (const n of entries) if (Object.hasOwn(SUPPORTED,n.dataset.supportLanguage)) n.remove();
    const remaining = [...details.querySelectorAll("[data-support-language]")];
    if (!remaining.length) { details.remove(); return; }
    const label = details.querySelector("summary [data-fixed-language]");
    if (label) label.textContent = "(" + remaining.map(n=>n.querySelector("h3").textContent).join(" · ") + ")";
  };

  const addLanguageStylesheet = () => {
    if (document.querySelector('link[data-ibajuraj-i18n-style]')) return;
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = "/i18n.css?v=portal4";
    link.dataset.ibajurajI18nStyle = "true";
    document.head.appendChild(link);
  };

  const addLanguageSwitcher = () => {
    const navigation = document.getElementById("mobile-navigation");
    if (!navigation || document.getElementById("site-language")) return;

    const wrapper = document.createElement("div");
    wrapper.className = "language-switcher";

    const label = document.createElement("label");
    label.htmlFor = "site-language";
    label.className = "visually-hidden";
    label.textContent = locale.meta?.languageLabel || "Jazyk";

    const select = document.createElement("select");
    select.id = "site-language";
    select.className = "language-select";
    select.setAttribute("aria-label", locale.meta?.languageLabel || "Jazyk");

    Object.entries({auto: LANGUAGE_PROFILE[currentLanguage].autoLabel, ...SUPPORTED}).forEach(([code, name]) => {
      const option = document.createElement("option");
      option.value = code;
      option.textContent = name;
      if(code!=="auto"){option.lang=profileFor(code).webTag;option.dir=profileFor(code).direction;}
      if(code==="auto"){
        option.title=t("Automaticky (podľa zariadenia)");
        option.setAttribute("aria-label",t("Automaticky (podľa zariadenia)"));
      }
      option.selected = code === preference;
      select.appendChild(option);
    });

    select.addEventListener("change", () => {
      const next = select.value === "auto" ? "auto" : normalizeLanguage(select.value) || "auto";
      try { localStorage.setItem(STORAGE_KEY, next); } catch (_) {}
      const url = new URL(window.location.href);
      url.searchParams.set("lang", next);
      window.location.assign(url.toString());
    });

    wrapper.append(label, select);
    navigation.appendChild(wrapper);
  };

  const addAppearanceSwitcher = () => {
    const footer=document.querySelector(".footer");
    if(!footer || document.getElementById("site-appearance"))return;
    const label=document.createElement("label");label.className="appearance-control";label.htmlFor="site-appearance";label.textContent=t("Vzhľad");
    const select=document.createElement("select");select.id="site-appearance";select.className="appearance-select";
    for(const [code,key] of [["auto","Automatický"],["light","Svetlý"],["dark","Tmavý"]]){
      const option=document.createElement("option");option.value=code;option.textContent=t(key);select.append(option);
    }
    select.value=appearance;
    select.addEventListener("change",()=>{appearance=select.value;try{localStorage.setItem(APPEARANCE_KEY,appearance);}catch(_){}applyAppearance();});
    label.append(select);footer.append(label);
  };
  const updateLocalizedInternalLinks = () => {
    if (preference === "auto") return;
    document.querySelectorAll('a[href]').forEach((link) => {
      const raw = link.getAttribute("href");
      if (!raw) return;
      try {
        const url = new URL(raw, window.location.href);
        if (url.origin !== location.origin || raw.startsWith("#") || !(/^(\/|\/index\.html|\/privacy\.html|\/support\.html|\/news\.html|\/apps\/[^/]+\/)$/).test(url.pathname)) return;
        url.searchParams.set("lang", preference);
        link.href = url.toString();
      } catch (_) {}
    });
  };

  const setCanonicalAlternates = () => {
    const basePath = location.pathname === "/index.html" ? "/" : location.pathname;
    document.querySelectorAll('link[rel="alternate"][hreflang]').forEach((node) => node.remove());
    Object.keys(SUPPORTED).forEach((code) => {
      const link = document.createElement("link");
      link.rel = "alternate";
      link.hreflang = profileFor(code).webTag;
      link.href = code === "sk"
        ? `https://ibajuraj.github.io${basePath}`
        : `https://ibajuraj.github.io${basePath}?lang=${code}`;
      document.head.appendChild(link);
    });
    const xDefault = document.createElement("link");
    xDefault.rel = "alternate";
    xDefault.hreflang = "x-default";
    xDefault.href = `https://ibajuraj.github.io${basePath}`;
    document.head.appendChild(xDefault);
  };

  const markNavigation = () => {
    const path = location.pathname === "/index.html" ? "/" : location.pathname;
    document.querySelectorAll("#mobile-navigation a").forEach(a => {
      const target = new URL(a.href, location.href);
      if (target.origin !== location.origin) return;
      const active = target.pathname === path || (target.pathname === "/" && path.startsWith("/apps/"));
      if (active) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    });
  };
  // Progressive enhancement; original legal text remains available without JS.
  const compactPrivacy = () => {
    if (!isPrivacyPage) return;
    const grid = document.querySelector(".legal-grid");
    if (!grid || grid.dataset.compact) return;
    grid.dataset.compact = "true";
    const cards = [...grid.querySelectorAll(".legal-card")], details = [];
    for (const card of cards) {
      const heading = card.querySelector("h2");
      if (!heading) continue;
      const d = document.createElement("details"), summary = document.createElement("summary");
      summary.append(heading); d.append(summary);
      const body = document.createElement("div"); body.className = "legal-content";
      while (card.firstChild) body.append(card.firstChild);
      d.append(body); card.append(d); details.push(d);
    }
    const controls = document.createElement("div"); controls.className = "privacy-controls";
    for (const [label, open] of [["Rozbaliť všetko", true], ["Zbaliť všetko", false]]) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "button secondary"; b.textContent = t(label);
      b.addEventListener("click", () => details.forEach(d => d.open = open));
      controls.append(b);
    }
    grid.before(controls);
    function revealHash() {
      let id = location.hash.slice(1);
      id = ({"lexdrive":"lex-drive","jurajcalc":"kalkulacka-2v1"})[id] || id;
      const card = cards.find(c => c.id === id);
      if (!card) return;
      card.querySelector("details").open = true;
      requestAnimationFrame(() => card.scrollIntoView({block:"start"}));
    }
    addEventListener("hashchange", revealHash);
    document.querySelectorAll(".legal-quicklinks a").forEach(a=>a.addEventListener("click",()=>requestAnimationFrame(revealHash)));
    revealHash();
  };
  const apply = async () => {
    await loadLocale();
    await loadPrivacyLocale();
    if (!localeLoaded || !privacyLoaded) {
      currentLanguage = "sk";
      locale = { meta: SK_META, strings: {} };
      privacyLocale = null;
      translationFallback = true;
    }
    window.IbaJurajI18n.language = currentLanguage;
    window.IbaJurajI18n.preference = preference;
    window.IbaJurajI18n.t = t;
    window.IbaJurajI18n.message = message;

    addLanguageStylesheet();
    updateMetadata();
    translateTextNodes();
    translateAttributes();
    translatePrivacyPage();
    updateLocalizedInternalLinks();
    updatePendingSupport();
    addLanguageSwitcher();
    addAppearanceSwitcher();
    compactPrivacy();
    markNavigation();
    setCanonicalAlternates();
    document.dispatchEvent(new Event("ibajuraj:language-ready"));
    if (!translationFallback) {
      if (explicit) { try { localStorage.setItem(STORAGE_KEY, preference); } catch (_) {} }
    }
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", apply, { once: true });
  } else {
    apply();
  }
})();