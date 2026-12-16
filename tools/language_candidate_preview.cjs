// Candidate-only browser projection: never writes runtime files, deploys or calls Apple/Telegram.
const {chromium,webkit}=require("playwright");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const root="http://127.0.0.1:8765";
const read=p=>fs.readFileSync(path.join(__dirname,"..",p),"utf8");
const config=JSON.parse(read("assets/appstore/config.json"));
const plan=JSON.parse(read("tools/language-candidate.json"));
const aux=JSON.parse(read("locales/auxiliary-pending.json"));
const pendingPrivacyTemplate=read("tools/language-review/privacy-source.html.txt");
assert.equal(plan.activationAuthorized,false);
assert.equal(plan.privacyApproved,false);
const languages=Object.keys(config.languageProfile);
assert.equal(languages.length,14);
const projection=Object.fromEntries(languages.map(l=>{
  const p=config.languageProfile[l];
  return [l,{name:p.name,storefront:p.storefront||plan.storefronts[l],appleLanguage:p.appleLanguage,autoLabel:p.autoLabel}];
}));
const override=s=>{
  const re=/const LANGUAGE_PROFILE = (\{[^\n]*\});/;
  assert(re.test(s));return s.replace(re,"const LANGUAGE_PROFILE = "+JSON.stringify(projection)+";");
};
const main=override(read("i18n.js"));
const link=override(read("link-i18n.js")).replace(/const data=(\{[^\n]*\});/,(_,raw)=>"const data="+JSON.stringify({...JSON.parse(raw),...aux})+";");
const catalog=JSON.parse(read("assets/appstore/catalog.json"));
const calc=catalog.apps.jurajcalc,lex=catalog.apps.lexdrive;
const fixture=(entry,langs)=>{
  const stamp=entry.locales.sk;
  entry.locales={sk:stamp};
  entry.verifiedLocalizations=Object.fromEntries(langs.map(l=>[l,{[stamp.version]:{source:"app-store-connect",language:l,version:stamp.version,date:stamp.date,notes:"Candidate fixture "+l,description:"Candidate description "+l}}]));
};
fixture(calc,languages);fixture(lex,["sk"]);
for(const entry of Object.values(catalog.apps))delete entry.reportedAppLanguages;
const languageEvidence=(entry,codes)=>({source:"public-app-store",version:entry.locales.sk.version,date:entry.locales.sk.date,codes});
calc.reportedAppLanguages=languageEvidence(calc,languages);
lex.reportedAppLanguages=languageEvidence(lex,["sk"]);
catalog.apps["strazca-terminov"].reportedAppLanguages={...languageEvidence(catalog.apps["strazca-terminov"],["sk","en"]),version:"stale"};
const tag=l=>l==="pt"?"pt-BR":l;
const engine=process.env.PORTAL_BROWSER==="webkit"?webkit:chromium;
const paths=["/","/apps/strazca-terminov/","/apps/lexdrive/","/apps/jurajcalc/","/apps/penazenka-kariet/","/news.html","/support.html","/privacy.html","/404.html"];
const fake=Buffer.from(JSON.stringify({v:1,s:"Demo",n:"Demo card",p:"000000009876"})).toString("base64url");
(async()=>{
  const browser=await engine.launch({headless:true});
  let checks=0;
  try {
    for(const l of languages){
      const ctx=await browser.newContext({locale:tag(l),viewport:{width:390,height:844},serviceWorkers:"block"});
      await ctx.route("**/*",route=>{
        const url=new URL(route.request().url());
        if(url.origin!==root)return route.abort();
        if(url.pathname==="/privacy.html"&&Object.hasOwn(aux,url.searchParams.get("lang")))return route.fulfill({contentType:"text/html; charset=utf-8",body:pendingPrivacyTemplate});
        // Only the isolated preview may project draft content into the rendering schema.
        // The real runtime deliberately rejects any privacy dictionary with review metadata.
        const match=url.pathname.match(/^\/locales\/privacy-([a-z]+)\.json$/);
        if(match&&Object.hasOwn(aux,match[1])){
          const draft=JSON.parse(read("locales/privacy-"+match[1]+".json"));
          assert.equal(draft.review.status,"draft");
          assert.equal(draft.review.translationApproved,false);
          assert.equal(draft.review.privacyApproved,false);
          const {review,...renderOnly}=draft;
          return route.fulfill({json:renderOnly});
        }
        if(url.pathname==="/i18n.js")return route.fulfill({contentType:"application/javascript",body:main});
        if(url.pathname==="/link-i18n.js")return route.fulfill({contentType:"application/javascript",body:link});
        if(url.pathname==="/assets/appstore/catalog.json")return route.fulfill({json:catalog});
        return route.continue();
      });
      const p=await ctx.newPage();
      await p.goto(root+"/");
      await p.waitForFunction(t=>document.documentElement.lang===t&&document.querySelector("#site-language"),tag(l));
      assert.equal(await p.locator("#site-language").inputValue(),"auto");
      for(const width of [390,1440]){
        await p.setViewportSize({width,height:844});
        for(const route of width===390?paths:["/","/support.html","/privacy.html"]){
          await p.goto(root+route+"?lang="+l);
          try {
            await p.waitForFunction(t=>document.documentElement.lang===t&&document.querySelector("#site-language"),tag(l));
          } catch(e) {
            const state=await p.evaluate(()=>({lang:document.documentElement.lang,module:window.IbaJurajI18n?.language,selector:document.querySelector("#site-language")?.value}));
            throw new Error("Candidate language failure: "+l+" "+route+" "+width+" "+JSON.stringify(state),{cause:e});
          }
          assert.equal(await p.locator("#site-language").inputValue(),l);
          assert.equal(await p.locator("#site-language option").count(),15);
          if(route==="/privacy.html"){
            assert.equal(await p.locator(".legal-card").count(),9);
            if(l!=="sk"){
              const expected=JSON.parse(read("locales/privacy-"+l+".json"));
              assert.equal(await p.locator(".legal-hero h1").textContent(),expected.hero.title);
              const exact=await p.evaluate(cards=>Object.entries(cards).every(([id,c])=>{
                const card=document.getElementById(id);
                const same=(selector,values)=>{
                  const actual=[...card.querySelectorAll(selector)];
                  return actual.length===values.length&&actual.every((n,i)=>{
                    const ref=document.createElement("div");ref.innerHTML=values[i];
                    const expectedLinks=[...ref.querySelectorAll("a")].map(a=>{
                      const url=new URL(a.getAttribute("href"),location.href);
                      if(url.origin===location.origin)url.searchParams.set("lang",new URL(location.href).searchParams.get("lang"));
                      return url.href;
                    });
                    return n.textContent===ref.textContent&&JSON.stringify([...n.querySelectorAll("a")].map(a=>a.href))===JSON.stringify(expectedLinks);
                  });
                };
                return card&&same("p",c.paragraphs||[])&&same("li",c.items||[]);
              }),expected.cards);
              assert(exact,"Privacy paragraphs or links missing: "+l);
            }
          }
          if(route==="/"){
            await p.waitForFunction(()=>document.querySelectorAll(".catalog-card [data-app-languages]").length===4);
            for(const [slug,count] of [["jurajcalc",14],["lexdrive",1],["strazca-terminov",0],["penazenka-kariet",0]]){
              const card=p.locator(".catalog-card").filter({has:p.locator('[data-version="'+slug+'"]')});
              assert.equal(await card.locator(".app-language-flag").count(),count);
              if(!count)assert.equal(await card.locator(".app-language-unknown").count(),1);
            }
          }
          if(route.startsWith("/apps/")){
            await p.locator("[data-app-languages]").waitFor({state:"visible"});
            const expected=route.includes("jurajcalc")?14:route.includes("lexdrive")?1:0;
            assert.equal(await p.locator(".app-language-flag").count(),expected);
            if(expected)assert((await p.locator(".app-language-names").textContent()).length>0);
            else assert.equal(await p.locator(".app-language-unknown").count(),1);
          }
          if(route==="/apps/jurajcalc/"){
            await p.waitForFunction(s=>document.querySelector("[data-release-notes]")?.textContent===s,"Candidate fixture "+l);
          }
          if(route==="/apps/lexdrive/"){
            const prefix=l==="sk"?"":JSON.parse(read("locales/"+l+".json")).strings["Obsah je dostupný iba v slovenčine."]+"\n\n";
            await p.waitForFunction(s=>document.querySelector("[data-release-notes]")?.textContent===s,prefix+"Candidate fixture sk");
          }
          assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),"Overflow: "+l+" "+route+" "+width);
          checks++;
        }
      }
      await p.setViewportSize({width:390,height:844});
      await p.goto(root+"/invite.html?code=ST-0000-0000-0000-0000&lang="+l);
      await p.waitForFunction(t=>document.documentElement.lang===t,tag(l));
      assert(await p.locator("#valid-actions").isVisible());
      await p.goto(root+"/card/?lang="+l+"#v1."+fake);
      await p.waitForFunction(t=>document.documentElement.lang===t,tag(l));
      assert.equal(await p.locator("#content .value").last().textContent(),"•••• 9876");
      assert.equal(await p.evaluate(()=>location.hash),"#v1."+fake);
      if(aux[l])assert.equal(await p.locator("#privacy").textContent(),aux[l].card.privacy);
      checks+=2;
      await ctx.close();
    }
    console.log("14-language candidate browser checks passed: "+checks+" route checks; no production activation");
  } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
