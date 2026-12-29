(() => {
  "use strict";
  const storefrontFor = code => (window.IbaJurajI18n?.storefronts?.[code] || "sk").toUpperCase();
  const allowed = {"strazca-terminov":6779741336,"lexdrive":6794546464,"jurajcalc":6777232702,"penazenka-kariet":6779166726};
  const tr = key => window.IbaJurajI18n?.t?.(key,key) || key;
  const lang = () => window.IbaJurajI18n?.language || "sk";
  let catalog = null;
  let generation = 0;
  const fallbackGalleries=new WeakMap();
  const el = (tag, text, cls) => {const n=document.createElement(tag); if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
  const record = slug => {
    const entry=catalog?.apps?.[slug];
    if(!entry || entry.id!==allowed[slug])return null;
    const l=lang(), actual=[l,"sk",...Object.keys(window.IbaJurajI18n?.supported || {})].find(k=>typeof entry.locales?.[k]?.version==="string" && entry.locales[k].version), data=entry.locales?.[actual];
    return data && typeof data.version==="string" && data.version ? {entry,data,actual}:null;
  };
  // A storefront identifies a public release, not the language of its text.
  const verified = (entry, language, release) => {
    const v = entry.verifiedLocalizations?.[language]?.[release.version];
    return v && v.source === "app-store-connect" && v.language === language &&
      v.version === release.version && v.date === release.date ? v : null;
  };
  // A localized name must carry the same published release and language provenance.
  const nameFor = (entry, release) => {
    const validName = value => typeof value==="string" && Array.from(value).length<=30 && !!value.trim() && Array.from(value).every(ch=>ch.charCodeAt(0)>=32&&ch.charCodeAt(0)!==127);
    const exact=verified(entry,lang(),release)?.name;
    if(validName(exact))return exact;
    const canonical=verified(entry,"sk",release)?.name;
    return validName(canonical)?canonical:tr(entry.name);
  };
  const missing = () => tr("Overený preklad zatiaľ nie je dostupný. Informácie nájdete v App Store.");
  const textFor = (entry, release, key) => {
    const v = verified(entry, lang(), release);
    if(typeof v?.[key] === "string" && v[key].trim())return v[key];
    // Use only an explicitly verified Slovak record for the same public release.
    const sk = verified(entry,"sk",release);
    if(lang()!=="sk" && typeof sk?.[key] === "string" && sk[key].trim()){
      return tr("Obsah je dostupný iba v slovenčine.")+"\n\n"+sk[key];
    }
    return missing();
  };
  const labelsForMedia=()=>[tr("Screenshoty z App Store"),tr("Screenshoty z App Store – slovenská lokalizácia"),tr("Ukážkové obrázky webu obsahujú ukážkové údaje; jazyk nemusí zodpovedať zvolenému jazyku.")];
  const validMedia=(slug,item)=>item && typeof item.sha256==="string" && /^[a-f0-9]{64}$/.test(item.sha256) &&
    typeof item.path==="string" && ["png","jpg","webp"].some(ext=>item.path==="assets/appstore/verified-media/"+slug+"/"+item.sha256+"."+ext) &&
    (!item.path.endsWith(".webp") || (item.encoding==="webp-lossless-v1" && typeof item.sourceSha256==="string" && /^[a-f0-9]{64}$/.test(item.sourceSha256))) &&
    Number.isInteger(item.width)&&Number.isInteger(item.height)&&item.width>=64&&item.height>=64&&item.width<=4096&&item.height<=4096&&item.width*item.height<=12000000;
  const currentMedia=(value,release,source)=>value?.source===source&&value.version===release.version&&value.date===release.date;
  function updateIcon(root,slug,r,renderGeneration){
    const value=r.entry.verifiedMedia?.icon,item=value?.image,icon=root.querySelector(".app-icon");
    if(!icon||!currentMedia(value,r.data,"public-app-store")||!validMedia(slug,item)||item.width!==item.height)return;
    const candidate=new Image();
    candidate.onload=()=>{if(renderGeneration===generation&&candidate.naturalWidth===item.width&&candidate.naturalHeight===item.height)icon.src="/"+item.path;};
    candidate.src="/"+item.path;
  }
  // Apple-reported app languages are distinct from web and ASC text locales.
  const languageFlags={"sk":"🇸🇰","cs":"🇨🇿","en":"🇬🇧","de":"🇩🇪","pl":"🇵🇱","hu":"🇭🇺","es":"🇪🇸","fr":"🇫🇷","hr":"🇭🇷","it":"🇮🇹","nl":"🇳🇱","pt":"🇧🇷","ro":"🇷🇴","ru":"🇷🇺","pt-br":"🇧🇷","pt-pt":"🇵🇹","en-us":"🇺🇸","en-gb":"🇬🇧"};
  function renderAppLanguages(root,r,heading){
    if(!heading)return;
    let box=root.querySelector("[data-app-languages]");
    if(!box){box=el("div",undefined,"app-languages");box.dataset.appLanguages="";heading.insertAdjacentElement("afterend",box);}
    box.replaceChildren();
    const evidence=r.entry.reportedAppLanguages;
    const publicValid=evidence?.source==="public-app-store"&&evidence.version===r.data.version&&evidence.date===r.data.date&&Array.isArray(evidence.codes)&&evidence.codes.length>0&&evidence.codes.length<=80&&evidence.codes.every(c=>typeof c==="string"&&/^[a-z]{2,3}(?:-[a-z0-9]{2,8}){0,2}$/.test(c));
    // Lex Drive's public language-code response is intermittently absent.
    // For this app only, use the exact current Slovak App Store Connect localization
    // as a narrowly scoped fallback; do not infer app languages for other products.
    const slug=root.querySelector("[data-version]")?.dataset.version||root.dataset.product;
    const ascSk=r.entry.verifiedLocalizations?.sk?.[r.data.version];
    const lexDriveSkFallback=slug==="lexdrive"&&ascSk?.source==="app-store-connect"&&ascSk.language==="sk"&&ascSk.version===r.data.version&&ascSk.date===r.data.date;
    const codesSource=publicValid?evidence.codes:lexDriveSkFallback?["sk"]:null;
    if(!codesSource){box.append(el("span",tr("Jazyky aplikácie: údaj nie je dostupný"),"app-language-unknown"));return;}
    box.append(el("span",tr("Jazyky aplikácie (App Store)")+":","app-language-label"));
    let names;
    try{names=new Intl.DisplayNames([lang()==="pt"?"pt-BR":lang()],{type:"language"});}catch(_){}
    const list=el("span",undefined,"app-language-flags");
    const codes=[...new Set(codesSource)].sort((a,b)=>a==="sk"?-1:b==="sk"?1:a.localeCompare(b));
    for(const code of codes){
      let name=code;try{name=names?.of(code)||code;}catch(_){}
      const flag=languageFlags[code];
      const item=el("span",flag||code.toUpperCase(),"app-language-flag");
      item.title=name;item.setAttribute("role","img");item.setAttribute("aria-label",name);
      // The enclosing home card is a link; no nested interactive control.
      list.append(item);
    }
    box.append(list);
    if(root.matches("[data-product]")){
      const detail=el("span",undefined,"app-language-names");
      detail.textContent=codes.map(c=>{try{return names?.of(c)||c;}catch(_){return c;}}).join(" · ");
      box.append(detail);
    }
  }
  const date = value => {const d=new Date(value);return Number.isFinite(d.getTime())?new Intl.DateTimeFormat(lang()==="pt"?"pt-BR":lang(),{dateStyle:"medium",timeZone:"UTC"}).format(d):"";};
  const label = r => [tr("Verzia")+" "+r.data.version,date(r.data.date),r.actual!==lang()?tr("Údaje z iného obchodu App Store")+" ("+storefrontFor(r.actual)+")":""].filter(Boolean).join(" · ");
  function render(){
    if(!catalog)return;
    const renderGeneration=++generation;
    document.querySelectorAll("[data-version]").forEach(n=>{const r=record(n.dataset.version);n.textContent=r?label(r):"";});
    document.querySelectorAll(".catalog-card").forEach(root=>{
      const slug=root.querySelector("[data-version]")?.dataset.version,r=slug&&record(slug);
      if(r){
        updateIcon(root,slug,r,renderGeneration);
        const heading=root.querySelector("h3");if(heading)heading.textContent=nameFor(r.entry,r.data);
        renderAppLanguages(root,r,heading);
      }
    });
    document.querySelectorAll("[data-product]").forEach(root=>{
      const slug=root.dataset.product,r=record(slug);if(!r)return;
      const {data}=r;
      const title=nameFor(r.entry,data),heading=root.querySelector("h1");
      if(heading)heading.textContent=title;
      renderAppLanguages(root,r,heading);
      document.title=title+" – IbaJuraj Apps";
      const ogTitle=document.querySelector('meta[property="og:title"]');if(ogTitle)ogTitle.content=document.title;
      updateIcon(root,slug,r,renderGeneration);
      for(const [selector,key] of [["[data-release-notes]","notes"],["[data-description]","description"]]){const n=root.querySelector(selector);if(n)n.textContent=textFor(r.entry,data,key);}
      const os=root.querySelector("[data-min-os]");if(os && data.minOS){os.hidden=false;os.textContent=tr("Minimálna verzia iOS")+": "+data.minOS;}
      const history=root.querySelector("[data-history]");if(history){
        history.replaceChildren();
        for(const item of (data.history||[])){if(!item.version || item.version===data.version)continue;const d=el("details",undefined,"portal-detail"),s=el("summary",tr("Verzia")+" "+item.version+" · "+date(item.date));d.append(s,el("p",textFor(r.entry,item,"notes"),"store-copy"));history.append(d);}
        root.querySelector("[data-history-empty]").hidden=history.childElementCount>0;
      }
      const gallery=root.querySelector("[data-gallery]");
      // Only exact ASC placement provenance is eligible for a localized gallery.
      // The old storefront image array is intentionally not used.
      if(gallery){
        const note=root.querySelector(".gallery-data-notice"),labels=labelsForMedia();
        if(note && gallery.dataset.storeGallery!=="true")note.textContent=labels[2];
        const galleries=r.entry.verifiedMedia?.galleries;
        const chosen=[lang(),"sk"].find(l=>{
          const v=galleries?.[l];
          return currentMedia(v,data,"app-store-connect")&&v.language===l&&
            ["asset-library","screenshot-sets"].includes(v.method)&&Array.isArray(v.images)&&v.images.length>=1&&v.images.length<=8&&
            v.images.every(item=>validMedia(slug,item)&&item.width>=200&&item.height>item.width);
        });
        const mediaKey=chosen?JSON.stringify([chosen,data.version,data.date,galleries[chosen].images.map(i=>i.sha256)]):"";
        if(gallery.dataset.storeGallery==="true"&&gallery.dataset.mediaKey!==mediaKey){
          const fallback=(fallbackGalleries.get(gallery)||[]).filter(a=>!a.firstChild?.complete||a.firstChild.naturalWidth>0);
          delete gallery.dataset.storeGallery;delete gallery.dataset.mediaLanguage;delete gallery.dataset.mediaKey;
          gallery.replaceChildren(...fallback);gallery.hidden=!fallback.length;
          if(note)note.textContent=labels[2];
          if(!fallback.length)document.dispatchEvent(new Event("ibajuraj:gallery-fallback"));
        }
        if(chosen&&gallery.dataset.storeGallery==="true"&&gallery.dataset.mediaKey===mediaKey){
          if(note)note.textContent=labels[chosen===lang()?0:1];
        }else if(chosen){
          const links=galleries[chosen].images.map(item=>new Promise(resolve=>{
            const a=el("a");a.href="/"+item.path;a.target="_blank";a.rel="noopener noreferrer";a.setAttribute("aria-label",tr("Ukážky aplikácie"));
            const img=el("img");img.alt="";img.decoding="async";img.width=item.width;img.height=item.height;a.append(img);
            img.onload=()=>resolve(img.naturalWidth===item.width&&img.naturalHeight===item.height?a:null);
            img.onerror=()=>resolve(null);img.src=a.href;
          }));
          Promise.all(links).then(nodes=>{
            if(renderGeneration!==generation||nodes.some(n=>!n))return;
            if(gallery.dataset.storeGallery!=="true")fallbackGalleries.set(gallery,[...gallery.children]);
            gallery.dataset.storeGallery="true";gallery.dataset.mediaLanguage=chosen;gallery.dataset.mediaKey=mediaKey;
            gallery.replaceChildren(...nodes);gallery.hidden=false;
            if(note)note.textContent=labels[chosen===lang()?0:1];
          });
        }
      }
    });
    document.querySelectorAll("#news-filter option").forEach(option=>{
      const r=record(option.value);if(r)option.textContent=nameFor(r.entry,r.data);
    });
    document.querySelectorAll(".support-shortcuts a.shortcut").forEach(a=>{
      const slug=new URL(a.href,location.href).searchParams.get("app"),r=record(slug),label=a.querySelector("strong");
      if(r&&label)label.textContent=nameFor(r.entry,r.data);
    });
    // Preserve form option values and submission routing; change only visible labels.
    document.querySelectorAll("form select option").forEach(option=>{
      const slug=Object.keys(allowed).find(k=>catalog.apps?.[k]?.name===option.value),r=slug&&record(slug);
      if(r)option.textContent=nameFor(r.entry,r.data);
    });
    document.querySelectorAll('a[href*="apps.apple.com/"]').forEach(a=>{
      try{
        const u=new URL(a.href);
        if(u.protocol!=="https:"||u.hostname!=="apps.apple.com")return;
        const id=Number(u.pathname.match(/id(\d+)$/)?.[1]);
        const slug=Object.keys(allowed).find(k=>allowed[k]===id),r=slug&&record(slug);
        if(!r)return;
        const p=u.pathname.split("/");p[1]=storefrontFor(r.actual).toLowerCase();
        u.pathname=p.join("/");u.searchParams.set("l",r.actual);a.href=u.toString();
      }catch(_){/* Preserve the static link. */}
    });
    document.querySelectorAll("[data-news]").forEach(list=>{
      const filter=document.getElementById("news-filter")?.value||"";
      const entries=Object.keys(allowed).filter(slug=>!filter||slug===filter).flatMap(slug=>{const r=record(slug);if(!r)return [];const all=[r.data,...(r.data.history||[]).filter(h=>h.version!==r.data.version)];return all.map(release=>({slug,r:{...r,data:release}}));});
      entries.sort((a,b)=>String(b.r.data.date||"").localeCompare(String(a.r.data.date||"")));
      const limit=Number(list.dataset.news)||entries.length;list.replaceChildren();
      for(const {slug,r} of entries.slice(0,limit)){
        const article=el("article",undefined,"news-item"),title=el("h3"),a=el("a",nameFor(r.entry,r.data),"text-link");
        a.href="/apps/"+slug+"/"; if(window.IbaJurajI18n?.preference!=="auto")a.href+="?lang="+lang();
        title.append(a);article.append(title,el("p",label(r)));
        {const detail=el("details"),summary=el("summary",tr("Čo je nové?"));detail.append(summary,el("p",textFor(r.entry,r.data,"notes")));article.append(detail);}
        list.append(article);
      }
      const empty=list.parentElement.querySelector("[data-news-empty]");if(empty)empty.hidden=list.childElementCount>0;
    });
  }
  document.addEventListener("ibajuraj:language-ready",render);
  document.addEventListener("DOMContentLoaded",async()=>{
    document.getElementById("news-filter")?.addEventListener("change",render);
    const legacy=document.getElementById("legacy-support-form");
    if(legacy){const p=new URLSearchParams(location.search);if(location.hash==="#support"||["app","type","subject"].some(k=>p.has(k)))legacy.open=true;
      window.addEventListener("hashchange",()=>{if(location.hash==="#support")legacy.open=true;});}
    try{const response=await fetch("/assets/appstore/catalog.json",{cache:"no-cache"});if(!response.ok)return;const d=await response.json();if(d.schemaVersion!==1)return;catalog=d;render();}catch(_){/* Static content and verified gallery remain available. */}
  },{once:true});
})();
