// Localizes only the two public deep-link landing pages; never touches invitation or card payloads.
(() => {
  // Same registry projection and preference rules as i18n.js.
  const LANGUAGE_PROFILE = {"sk":{"name":"Slovenčina","storefront":"sk","appleLanguage":"sk","autoLabel":"Automaticky","webTag":"sk","formatLocale":"sk","direction":"ltr","aliases":[]},"cs":{"name":"Čeština","storefront":"cz","appleLanguage":"cs","autoLabel":"Automaticky","webTag":"cs","formatLocale":"cs","direction":"ltr","aliases":["cz"]},"en":{"name":"English","storefront":"us","appleLanguage":"en","autoLabel":"Automatic","webTag":"en","formatLocale":"en-US","direction":"ltr","aliases":["en-US"]},"de":{"name":"Deutsch","storefront":"de","appleLanguage":"de","autoLabel":"Automatisch","webTag":"de","formatLocale":"de-DE","direction":"ltr","aliases":["de-DE"]},"pl":{"name":"Polski","storefront":"pl","appleLanguage":"pl","autoLabel":"Automatycznie","webTag":"pl","formatLocale":"pl","direction":"ltr","aliases":[]},"hu":{"name":"Magyar","storefront":"hu","appleLanguage":"hu","autoLabel":"Automatikus","webTag":"hu","formatLocale":"hu","direction":"ltr","aliases":[]}};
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
  let stored=null;try{stored=localStorage.getItem("ibajuraj-language");}catch(_){}
  const param=new URLSearchParams(location.search).get("lang");
  const {preference,language:lang}=resolvePreference(param,stored,navigator.languages||[navigator.language]);
  const data={"cs":{"invite":{"brand":"Pozvánka do sdílené skupiny","eyebrow":"Pozvánka","title":"Otevřete pozvánku v aplikaci.","lead":"Pokud máte Strážca Termínov nainstalovaný, použijte tlačítko níže.","codeLabel":"Kód pozvánky","open":"Otevřít pozvánku v aplikaci","store":"Stáhnout Strážca Termínov","copy":"Kopírovat kód","note":"Po instalaci znovu otevřete původní odkaz. Pozvánku lze přijmout také pomocí kódu.","invalid":"Tento odkaz neobsahuje platný kód pozvánky. Požádejte odesílatele o nový odkaz.","invalidLead":"Platnost odkazu se nepodařilo ověřit.","opening":"Otevírám aplikaci…","openFail":"Aplikace se neotevřela? Nainstalujte ji z App Store nebo zadejte kód ručně.","copied":"Kód byl zkopírován.","copyFail":"Kód se nepodařilo zkopírovat. Zkuste to ručně.","privacy":"Ochrana soukromí"},"card":{"title":"Sdílená karta","lead":"Pokud máte Peňaženku Kariet nainstalovanou, odkaz by měl otevřít aplikaci a nabídnout uložení karty.","privacy":"Odkaz obsahuje zakódované, nikoli zašifrované údaje karty včetně jejího čísla. Tato stránka je čte lokálně z fragmentu URL. Údaje může přečíst každý, kdo má odkaz. Sdílejte jej pouze s určeným příjemcem.","store":"Stáhnout / otevřít v App Store","merchant":"Obchod","card":"Karta","number":"Číslo karty","invalid":"Sdílený odkaz je neplatný nebo poškozený."}},"en":{"invite":{"brand":"Shared group invitation","eyebrow":"Invitation","title":"Open the invitation in the app.","lead":"If Strážca Termínov is installed, use the button below.","codeLabel":"Invitation code","open":"Open invitation in app","store":"Get Strážca Termínov","copy":"Copy code","note":"After installing the app, reopen the original link. You can also accept the invitation manually using its code.","invalid":"This link does not contain a valid invitation code. Ask the sender for a new link.","invalidLead":"The link could not be verified.","opening":"Opening the app…","openFail":"Didn't open? Install from the App Store or use the code manually.","copied":"Code copied.","copyFail":"Unable to copy the code. Please copy it manually.","privacy":"Privacy policy"},"card":{"title":"Shared card","lead":"If Peňaženka Kariet is installed, this link should open the app and offer to save the card.","privacy":"The link contains encoded, not encrypted, card data, including the card number. This page reads the data locally from the URL fragment. Anyone with the link can read the data. Share it only with the intended recipient.","store":"Get / open in App Store","merchant":"Store","card":"Card","number":"Card number","invalid":"Invalid or damaged card-sharing link."}},"de":{"invite":{"brand":"Einladung zu einer geteilten Gruppe","eyebrow":"Einladung","title":"Einladung in der App öffnen.","lead":"Wenn Strážca Termínov installiert ist, nutzen Sie die Schaltfläche unten.","codeLabel":"Einladungscode","open":"Einladung in der App öffnen","store":"Strážca Termínov laden","copy":"Code kopieren","note":"Nach der Installation den ursprünglichen Link erneut öffnen. Alternativ können Sie den Einladungscode manuell eingeben.","invalid":"Dieser Link enthält keinen gültigen Einladungscode. Bitten Sie den Absender um einen neuen Link.","invalidLead":"Der Link konnte nicht überprüft werden.","opening":"App wird geöffnet…","openFail":"App öffnet sich nicht? Installieren Sie sie aus dem App Store oder geben Sie den Code manuell ein.","copied":"Code kopiert.","copyFail":"Code konnte nicht kopiert werden. Bitte manuell kopieren.","privacy":"Datenschutz"},"card":{"title":"Geteilte Karte","lead":"Wenn Peňaženka Kariet installiert ist, sollte der Link die App öffnen und das Speichern der Karte anbieten.","privacy":"Der Link enthält kodierte, nicht verschlüsselte Kartendaten einschließlich der Kartennummer. Diese Seite liest die Daten lokal aus dem URL-Fragment. Jeder, der den Link hat, kann die Daten lesen. Teilen Sie ihn nur mit dem vorgesehenen Empfänger.","store":"Im App Store laden / öffnen","merchant":"Geschäft","card":"Karte","number":"Kartennummer","invalid":"Ungültiger oder beschädigter Freigabelink."}},"pl":{"invite":{"brand":"Zaproszenie do grupy współdzielonej","eyebrow":"Zaproszenie","title":"Otwórz zaproszenie w aplikacji.","lead":"Jeśli masz Strážca Termínov, użyj przycisku poniżej.","codeLabel":"Kod zaproszenia","open":"Otwórz zaproszenie","store":"Pobierz Strážca Termínov","copy":"Kopiuj kod","note":"Po instalacji ponownie otwórz pierwotny link. Zaproszenie można także przyjąć ręcznie za pomocą kodu.","invalid":"Link nie zawiera prawidłowego kodu zaproszenia. Poproś nadawcę o nowy link.","invalidLead":"Nie udało się zweryfikować linku.","opening":"Otwieranie aplikacji…","openFail":"Aplikacja się nie otworzyła? Zainstaluj ją z App Store lub użyj kodu ręcznie.","copied":"Kod skopiowany.","copyFail":"Nie można skopiować kodu. Skopiuj go ręcznie.","privacy":"Polityka prywatności"},"card":{"title":"Udostępniona karta","lead":"Jeśli masz Peňaženka Kariet, link powinien otworzyć aplikację i umożliwić zapisanie karty.","privacy":"Link zawiera zakodowane, a nie zaszyfrowane dane karty, w tym jej numer. Ta strona odczytuje dane lokalnie z fragmentu adresu URL. Każdy, kto ma link, może odczytać dane. Udostępniaj go tylko zamierzonemu odbiorcy.","store":"Pobierz / otwórz w App Store","merchant":"Sklep","card":"Karta","number":"Numer karty","invalid":"Nieprawidłowy lub uszkodzony link do karty."}},"hu":{"invite":{"brand":"Meghívás megosztott csoportba","eyebrow":"Meghívó","title":"Nyissa meg a meghívót az alkalmazásban.","lead":"Ha telepítette a Strážca Termínov alkalmazást, használja az alábbi gombot.","codeLabel":"Meghívókód","open":"Meghívó megnyitása","store":"Strážca Termínov letöltése","copy":"Kód másolása","note":"Telepítés után nyissa meg újra az eredeti hivatkozást. A meghívókódot kézzel is beírhatja.","invalid":"A hivatkozás nem tartalmaz érvényes meghívókódot. Kérjen újat a küldőtől.","invalidLead":"A hivatkozás nem ellenőrizhető.","opening":"Alkalmazás megnyitása…","openFail":"Nem nyílt meg? Telepítse az App Store-ból, vagy adja meg kézzel a kódot.","copied":"Kód másolva.","copyFail":"Nem sikerült másolni a kódot. Másolja kézzel.","privacy":"Adatvédelmi szabályzat"},"card":{"title":"Megosztott kártya","lead":"Ha telepítette a Peňaženka Kariet alkalmazást, a hivatkozás megnyitja, és felajánlja a kártya mentését.","privacy":"A hivatkozás kódolt, de nem titkosított kártyaadatokat tartalmaz, beleértve a kártyaszámot is. Ez az oldal helyben, az URL töredékéből olvassa ki az adatokat. Bárki elolvashatja az adatokat, aki rendelkezik a hivatkozással. Csak a kívánt címzettel ossza meg.","store":"Letöltés / megnyitás az App Store-ban","merchant":"Üzlet","card":"Kártya","number":"Kártyaszám","invalid":"Érvénytelen vagy sérült kártyamegosztási hivatkozás."}}};
  // These are static landing pages. Keep invite/card payloads and fragments untouched.
  if(lang!=="sk"&&!Object.prototype.hasOwnProperty.call(data,lang)){applyLanguageMetadata(document.documentElement,"sk");return;}
  applyLanguageMetadata(document.documentElement,lang);
  const home=document.getElementById("home");if(home){const u=new URL(home.href,location.href);if(u.origin===location.origin){u.searchParams.set("lang",preference);home.href=u.toString();}}
  // Locale availability is not storefront availability. Use the same public catalog
  // as product pages; missing or failed evidence leaves the static SK link intact.
  const store=document.querySelector("#store,#app-store");
  if(store){
    const selectStore=async()=>{
      try{
        const u=new URL(store.href);
        const card=location.pathname.startsWith("/card/");
        const slug=card?"penazenka-kariet":"strazca-terminov",id=card?6779166726:6779741336;
        if(u.protocol!=="https:"||u.hostname!=="apps.apple.com"||Number(u.pathname.match(/id(\d+)$/)?.[1])!==id)return;
        const response=await fetch("/assets/appstore/catalog.json",{cache:"no-cache",credentials:"omit",referrerPolicy:"no-referrer"});
        if(!response.ok)return;
        const catalog=await response.json(),entry=catalog.schemaVersion===1&&catalog.apps?.[slug];
        if(!entry||entry.id!==id)return;
        const actual=[lang,"sk",...Object.keys(LANGUAGE_PROFILE)].find(k=>typeof entry.locales?.[k]?.version==="string"&&entry.locales[k].version);
        if(!actual)return;
        const p=u.pathname.split("/");p[1]=LANGUAGE_PROFILE[actual].storefront;
        u.pathname=p.join("/");u.searchParams.set("l",LANGUAGE_PROFILE[actual].appleLanguage);store.href=u.toString();
      }catch(_){/* No external lookup, no payload transmission and no guessed storefront. */}
    };
    void selectStore();
  }
  if(lang==="sk")return;
  const isCard=location.pathname.startsWith("/card/");
  const tr=isCard?data[lang].card:data[lang].invite;
  const put=(selector,key)=>{const el=document.querySelector(selector);if(el&&tr[key])el.textContent=tr[key];};
  if(isCard){
    put("#title","title");put("#lead","lead");put("#privacy","privacy");put("#store","store");
    document.querySelectorAll("#content .row .label").forEach((x,i)=>x.textContent=tr[["merchant","card","number"][i]]||x.textContent);
    const err=document.querySelector("#content .error");if(err)err.textContent=tr.invalid;
    document.title=tr.title+" – Peňaženka Kariet";
    return;
  }
  put(".invite-brand p","brand");put(".invite-card .eyebrow","eyebrow");
  put("#invite-title","title");
  put(".invite-code-label","codeLabel");
  put("#open-app","open");put("#app-store","store");put("#copy-code","copy");
  put("#valid-note","note");put("#invalid-note","invalid");
  const lead=document.getElementById("invite-description");
  if(lead)lead.textContent=lead.textContent.includes("Platnosť odkazu")?tr.invalidLead:tr.lead;
  const privacy=document.querySelector('.invite-footer a[href^="privacy.html"]');
  if(privacy){privacy.textContent=tr.privacy;privacy.href="privacy.html?lang="+(preference==="auto"?"auto":lang);}
  document.title=tr.title+" – Strážca Termínov";
  // Existing handlers change status text dynamically; translate only those known static messages.
  const status=document.getElementById("status");
  if(status){
    const mapping=new Map([
      ["Otváram aplikáciu…",tr.opening],
      ["Aplikácia sa neotvorila? Nainštalujte ju z App Store alebo použite kód ručne.",tr.openFail],
      ["Kód bol skopírovaný.",tr.copied],
      ["Kód sa nepodarilo skopírovať. Označte ho a skopírujte ručne.",tr.copyFail]
    ]);
    const translate=()=>{const next=mapping.get(status.textContent);if(next&&next!==status.textContent)status.textContent=next;};
    new MutationObserver(translate).observe(status,{childList:true,characterData:true,subtree:true});
    translate();
  }
})();
