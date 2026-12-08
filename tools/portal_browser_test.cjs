const {chromium,webkit}=require("playwright");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const root="http://127.0.0.1:8765";
const engine=process.env.PORTAL_BROWSER==="webkit"?"webkit":"chromium";
const screenshots="portal-preview/"+engine;
const config=JSON.parse(fs.readFileSync(path.join(__dirname,"../assets/appstore/config.json"),"utf8"));
const active=Object.keys(config.storefronts);
const pending=Object.keys(config.languageProfile).filter(l=>config.languageProfile[l].webStatus==="pending");
const tag=l=>config.languageProfile[l].webTag;
const hintCodes=[...fs.readFileSync("support.html","utf8").matchAll(/data-support-language="([^"]+)"/g)].map(m=>m[1]);
const pendingHints=pending.filter(l=>hintCodes.includes(l));
const routes=["/","/apps/strazca-terminov/","/apps/lexdrive/","/apps/jurajcalc/","/apps/penazenka-kariet/","/news.html","/support.html","/privacy.html","/404.html","/invite.html","/card/"];
(async()=>{
 const browser=await (engine==="webkit"?webkit:chromium).launch({headless:true});
 fs.mkdirSync(screenshots,{recursive:true});
 try{
 for(const width of [320,390,430,768,1024,1280,1440,1920,2560,3840]){
   for(const scheme of ["light","dark"]){
     const ctx=await browser.newContext({viewport:{width,height:844},colorScheme:scheme});
     await ctx.route("**/*",route=>route.request().url().startsWith(root)?route.continue():route.abort());
     const page=await ctx.newPage();
     for(const route of routes){
       await page.goto(root+route,{waitUntil:"domcontentloaded"});
       await page.waitForTimeout(120);
       const bounds=await page.evaluate(()=>({w:innerWidth,scroll:document.documentElement.scrollWidth}));
       assert(bounds.scroll<=bounds.w+2,"Horizontal overflow "+route+" "+width+" "+scheme+" "+JSON.stringify(bounds));
       if(width===390 && ["/","/apps/strazca-terminov/","/privacy.html","/support.html"].includes(route)){
         await page.screenshot({path:path.join(screenshots,(route.replaceAll("/","-").replaceAll(".","-")||"home")+"-"+scheme+".png")});
       }
       if(route==="/"){
         assert.equal(await page.locator("[data-gallery]").count(),0);
         const cards=await page.locator(".catalog-card").evaluateAll(nodes=>nodes.map(n=>({bottom:n.getBoundingClientRect().bottom,link:n.querySelector(".catalog-store").getBoundingClientRect().bottom,top:n.querySelector(".catalog-store").getBoundingClientRect().top})));
         for(const card of cards)assert(Math.abs(card.bottom-card.link)<=2,"App Store link not bottom-aligned");
         if(width>960)for(let i=0;i<cards.length;i+=2)assert(Math.abs(cards[i].top-cards[i+1].top)<=2,"Unequal App Store footer heights");
       }
       if(await page.locator("body.portal-page").count()){
         await page.locator("#site-appearance").waitFor({state:"attached"});
         if(route==="/privacy.html")await page.locator(".privacy-controls").waitFor({state:"visible"});
         const geometry=await page.evaluate(()=>{
           const rect=n=>{const r=n.getBoundingClientRect();return {left:r.left,right:r.right,width:r.width,height:r.height};};
           const nav=rect(document.querySelector(".nav"));
           const items=[...document.querySelectorAll("main > .section,main > .support-shortcuts,.footer,.privacy-controls")].filter(n=>n.getClientRects().length).map(n=>({name:n.className,...rect(n)}));
           const controls=[...document.querySelectorAll(".form-row select,.portal-control select,.appearance-select,.language-select")].filter(n=>n.getClientRects().length&&n.getBoundingClientRect().height>0).map(n=>({id:n.id,height:rect(n).height}));
           for(const [selector,parent] of [[".faq-section details",".faq-section"],[".privacy-card",".privacy-section"]]){
             const wrapper=document.querySelector(parent);
             if(wrapper)for(const n of wrapper.querySelectorAll(selector)){const r=rect(n),p=rect(wrapper);if(Math.abs(r.left-p.left)>2||Math.abs(r.right-p.right)>2)throw Error("Misaligned nested card "+selector);}
           }
           return {nav,items,controls};
         });
         for(const item of geometry.items){
           assert(Math.abs(item.left-geometry.nav.left)<=2 && Math.abs(item.right-geometry.nav.right)<=2,"Misaligned "+route+" "+width+" "+JSON.stringify(item));
         }
         for(const control of geometry.controls)assert(control.height>=47,"Short select "+route+" "+width+" "+JSON.stringify(control));
         assert((await page.locator("#site-language").evaluate(n=>getComputedStyle(n).backgroundImage)).includes("linear-gradient"),"Language select arrow missing");
         assert((await page.locator("#site-language option[value=auto]").textContent()).trim(),"Missing auto language label");
       }
       if(route.startsWith("/apps/")){
         await page.locator(".app-gallery").waitFor({state:"visible"});
         const image=page.locator(".app-gallery img").first();
         assert((await image.boundingBox()).width<=(width>960?211:191),"Oversized screenshot");
         assert(await page.locator(".portal-detail").first().evaluate(n=>n.open));
         await page.locator(".portal-detail summary").first().click();
         assert(!(await page.locator(".portal-detail").first().evaluate(n=>n.open)));
       }
     }
     await ctx.close();
   }
 }
 const ctx=await browser.newContext({viewport:{width:390,height:844}});
 await ctx.route("**/*",route=>route.request().url().startsWith(root)?route.continue():route.abort());
 const page=await ctx.newPage();
 for(const lang of active){
   await page.goto(root+"/apps/lexdrive/?lang="+lang);
   await page.waitForFunction(l=>document.documentElement.lang===l,tag(lang));
   await page.locator("#site-language").waitFor({state:"attached"});
   assert.equal(await page.locator("#site-language").inputValue(),lang);
 }
 await page.goto(root+"/index.html?app=strazca-terminov&type=technical#support");
 assert(await page.locator("#legacy-support-form").evaluate(n=>n.open));
 assert.equal(await page.locator("#app").inputValue(),"Strážca Termínov");
 await page.goto(root+"/support.html?app=lexdrive&type=suggestion#support");
 assert.equal(await page.locator("#app").inputValue(),"Lex Drive");
 assert.equal(await page.locator("#message-type").inputValue(),"Návrh na zlepšenie");
 await page.setViewportSize({width:1440,height:844});
 const email=page.locator("#email"),version=page.locator("#app-version");
 assert(Math.abs((await email.boundingBox()).width-(await version.boundingBox()).width)<=2,"Email must span hidden device column");
 await page.locator("#message-type").selectOption("Technický problém");
 assert(await page.locator("#device").isVisible());
 assert((await email.boundingBox()).width<(await version.boundingBox()).width);
 await page.setViewportSize({width:390,height:844});
 assert(Math.abs((await email.boundingBox()).width-(await version.boundingBox()).width)<=2);
 await page.locator("#message-type").selectOption("Návrh na zlepšenie");
 await page.locator("#message").fill("Test support message");
 assert.equal(await page.locator("#message-count").textContent(),"20 / 2000");
 assert.equal(await page.locator("#app-version").count(),1);
 // No actual submission: validate both forms and their payloads locally.
 for(const route of ["/?lang=sk#support","/support.html?lang=sk#support"]){
   await page.goto(root+route);
   const form=page.locator("#contact-form");
   assert(await form.evaluate(f=>{
     const h=f.querySelector('input[name="_gotcha"]'),r=h.getBoundingClientRect(),fr=f.getBoundingClientRect(),s=getComputedStyle(h);
     return h.type==="text"&&!h.disabled&&h.tabIndex===-1&&h.getAttribute("aria-hidden")==="true"
       && s.opacity==="0"&&s.pointerEvents==="none"&&r.width<=1&&r.height<=1
       && r.left>=fr.left-2&&r.right<=fr.right+2&&r.top>=fr.top-2&&r.bottom<=fr.bottom+2
       && new FormData(f).get("_gotcha")==="";
   }),"Honeypot must remain inside form and serialized");
   assert.equal(await page.locator("#email").getAttribute("required"),null);
   assert((await page.locator("#email-hint").textContent()).includes("očakávate odpoveď"));
   await page.locator("#app").selectOption("Lex Drive");
   await page.locator("#message-type").selectOption("Návrh na zlepšenie");
   await page.locator("#message").fill("Test support message");
   await page.locator("#email").fill("");
   assert(await form.evaluate(f=>{
     const data=new FormData(f);
     return f.querySelector("#email").checkValidity() &&
       ["email","zariadenie_a_ios","verzia_aplikacie","predmet"].every(k=>!data.has(k)) &&
       ["aplikacia","typ_spravy","sprava","_subject","_gotcha"].every(k=>data.has(k));
   }));
   await page.locator("#message-type").selectOption("Technický problém");
   await page.locator("#device").fill(" iPhone 14 ");
   await page.locator("#app-version").fill(" 1.0 ");
   assert(await form.evaluate(f=>{
     const data=new FormData(f);
     return data.get("zariadenie_a_ios")==="iPhone 14" && data.get("verzia_aplikacie")==="1.0";
   }));
   await page.locator("#message-type").selectOption("Návrh na zlepšenie");
   assert(await form.evaluate(f=>!new FormData(f).has("zariadenie_a_ios")));
   await page.locator("#email").fill("invalid");
   assert.equal(await form.evaluate(f=>f.querySelector("#email").checkValidity()),false);
   await page.locator("#email").fill("test@example.invalid");
   assert(await form.evaluate(f=>f.querySelector("#email").checkValidity()&&new FormData(f).get("email")==="test@example.invalid"));
 }
 // Language policy is localized, additional guidance is explicitly not full website translation.
 await page.goto(root+"/news.html?lang=en");
 await page.waitForFunction(()=>document.querySelector("[data-news-language]")?.textContent.includes("published in Slovak"));
 await page.goto(root+"/support.html?lang=en");
 await page.waitForFunction(()=>document.querySelector("[data-support-language-policy]")?.textContent.includes("any language"));
 assert.equal(await page.locator("[data-discussion-privacy]").count(),1);
 await page.waitForFunction(count=>document.querySelectorAll("#additional-support-languages [data-support-language]").length===count,pendingHints.length);
 assert.equal(await page.locator("#site-language option[value=fr]").count(),active.includes("fr")?1:0);
 if(pendingHints.length){
   await page.locator("#additional-support-languages summary").click();
   for(const l of pendingHints)assert(await page.locator('[data-support-language="'+l+'"]').isVisible());
   if(pendingHints.includes("fr"))assert((await page.locator('[data-support-language="fr"]').textContent()).includes("pas encore disponible en français"));
   if(pendingHints.includes("pt"))assert.equal(await page.locator('[data-support-language="pt"]').getAttribute("lang"),"pt-BR");
 }else assert.equal(await page.locator("#additional-support-languages").count(),0);
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),"Support language overflow");
 // Candidate dictionaries must not silently activate pending languages.
 for(const l of pending){
   await page.goto(root+"/support.html?lang="+l);
   await page.locator("#site-language").waitFor({state:"attached"});
   assert.equal(await page.locator("#site-language option[value="+l+"]").count(),0);
   assert.notEqual(await page.locator("html").getAttribute("lang"),tag(l));
 }
 // Explicit unsupported locale must honor the same valid saved preference as the main UI.
 await page.evaluate(()=>localStorage.setItem("ibajuraj-language","sk"));
 for(const route of ["/invite.html","/card/"]){
   const unsupported=pending[0]||"ja";
   await page.goto(root+route+"?lang="+unsupported,{waitUntil:"load"});
   assert.equal(await page.locator("html").getAttribute("lang"),"sk");
 }
 // Shared-link locale and storefront regression, using synthetic data only.
 const fakeCard=Buffer.from(JSON.stringify({v:1,s:"Demo",n:"Demo card",p:"000000009876"})).toString("base64url");
 const publicCatalog=JSON.parse(fs.readFileSync("assets/appstore/catalog.json","utf8"));
 for(const l of active){
   for(const [route,slug,selector] of [
     ["/invite.html?code=ST-0000-0000-0000-0000","strazca-terminov","#app-store"],
     ["/card/","penazenka-kariet","#store"]]){
     const url=root+route+(route.includes("?")?"&":"?")+"lang="+l+(slug==="penazenka-kariet"?"#v1."+fakeCard:"");
     await page.goto(url,{waitUntil:"load"});
     await page.waitForFunction(t=>document.documentElement.lang===t,tag(l));
     const record=publicCatalog.apps[slug],actual=[l,"sk",...active].find(k=>record.locales?.[k]?.version);
     const expected=config.storefronts[actual]||"sk";
     await page.waitForFunction(({selector,expected})=>new URL(document.querySelector(selector).href).pathname.split("/")[1]===expected,{selector,expected});
     if(slug==="penazenka-kariet"){
       assert.equal(await page.locator("#content .value").last().textContent(),"•••• 9876");
       assert.equal(await page.locator("#content .value").count(),3);
       assert.equal(await page.evaluate(()=>location.hash),"#v1."+fakeCard);
       assert((await page.locator("#privacy").textContent()).length>100);
     }else assert(await page.locator("#valid-actions").isVisible());
   }
 }
 // Check deep links after initial navigation and language layout, without submitting.
 for(const width of [390,1440]){
   await page.setViewportSize({width,height:844});
   for(const lang of ["sk","en"]){
     await page.goto(root+"/support.html?app=lexdrive&type=technical&lang="+lang+"#support");
     await page.waitForFunction(l=>document.documentElement.lang===l&&document.querySelector("#site-language"),lang);
     await page.waitForFunction(()=>{
       const header=document.querySelector(".site-header").getBoundingClientRect();
       const heading=document.querySelector("#support-title").getBoundingClientRect();
       return heading.top>=header.bottom-1&&heading.bottom<=innerHeight;
     });
   }
 }
 await page.goto(root+"/support.html?lang=sk");
 await page.waitForFunction(()=>document.querySelector("#site-appearance"));
 await page.locator("#site-appearance").selectOption("dark");
 assert.equal(await page.locator("html").getAttribute("data-theme"),"dark");
 await page.goto(root+"/news.html?lang=sk");
 await page.waitForFunction(()=>document.querySelectorAll(".news-item").length>0);
 assert.equal(await page.locator("html").getAttribute("data-theme"),"dark");
 await page.locator("#news-filter").selectOption("jurajcalc");
 assert((await page.locator(".news-item").count())>0);
 for(const href of await page.locator(".news-item h3 a").evaluateAll(nodes=>nodes.map(n=>n.getAttribute("href"))))assert(href.includes("/apps/jurajcalc/"));
 await page.locator("#site-appearance").selectOption("light");
 assert.equal(await page.locator("html").getAttribute("data-theme"),"light");
 await page.locator("#site-appearance").selectOption("auto");
 assert.equal(await page.locator("html").getAttribute("data-theme"),null);
 assert.equal(await page.locator("#mobile-navigation a[aria-current=page]").count(),1);
 // Verify the same language and geometry contract on all main page types.
 for(const l of active){
   for(const width of [390,1024,1440]){
     await page.setViewportSize({width,height:844});
     for(const route of ["/","/news.html","/support.html","/privacy.html"]){
       await page.goto(root+route+"?lang="+l);
       await page.waitForFunction(l=>document.documentElement.lang===l&&document.querySelector("#site-appearance"),tag(l));
       assert.equal(await page.locator("html").getAttribute("dir"),config.languageProfile[l].direction);
       assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),"Locale overflow "+l+" "+route+" "+width);
     }
   }
 }
 await page.setViewportSize({width:390,height:844});
 // Isolated redirect fallback: test its local markup without navigating to GitHub.
 const redirect=await page.request.get(root+"/standard/");
 const redirectHTML=await redirect.text();
 assert(redirectHTML.includes("releases/latest"));
 await ctx.route("**/standard/",r=>r.fulfill({contentType:"text/html",body:redirectHTML.replace(/<meta http-equiv="refresh"[^>]*>/i,"")}));
 await page.evaluate(()=>localStorage.setItem("ibajuraj-appearance","dark"));
 for(const route of ["/invite.html","/card/","/standard/"]){
   await page.goto(root+route);
   assert.equal(await page.locator("html").getAttribute("data-theme"),"dark");
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2));
   const card=page.locator(".invite-card,.aux-card");
   assert((await card.boundingBox()).width<=362);
 }
 await page.evaluate(()=>localStorage.removeItem("ibajuraj-appearance"));
 await ctx.unroute("**/standard/");
 // Verified gallery is all-or-nothing and exact locale is not inferred from storefront.
 const mediaCatalog=JSON.parse(fs.readFileSync("assets/appstore/catalog.json","utf8"));
 const mediaApp=mediaCatalog.apps["lexdrive"],release=mediaApp.locales.sk;
 const png=await page.evaluate(()=>{const c=document.createElement("canvas");c.width=240;c.height=480;const x=c.getContext("2d");x.fillStyle="#aaa";x.fillRect(0,0,240,480);return c.toDataURL("image/png").split(",")[1];});
 const bytes=Buffer.from(png,"base64"),hash=require("node:crypto").createHash("sha256").update(bytes).digest("hex");
 const item={path:"assets/appstore/verified-media/lexdrive/"+hash+".png",sha256:hash,width:240,height:480};
 mediaApp.verifiedMedia={galleries:{sk:{source:"app-store-connect",language:"sk",version:release.version,date:release.date,method:"asset-library",displayGroup:"IPHONE_DYNAMIC_ISLAND_LARGE_PROFILE",images:[item]}}};
 await ctx.route("**/assets/appstore/catalog.json",r=>r.fulfill({json:mediaCatalog}));
 await ctx.route("**/"+item.path,r=>r.fulfill({contentType:"image/png",body:bytes}));
 await page.goto(root+"/apps/lexdrive/?lang=en");
 await page.waitForFunction(()=>document.querySelector("[data-gallery]")?.dataset.mediaLanguage==="sk");
 assert((await page.locator(".gallery-data-notice").textContent()).includes("Slovak localization"));
 assert.equal(await page.locator("[data-gallery] img").count(),1);
 await ctx.unroute("**/"+item.path);
 await ctx.route("**/"+item.path,r=>r.abort());
 await page.goto(root+"/apps/lexdrive/?lang=sk");
 await page.waitForFunction(()=>document.querySelector("[data-gallery] img")?.naturalWidth>0);
 assert.equal(await page.locator("[data-gallery]").getAttribute("data-store-gallery"),null);
 assert((await page.locator(".gallery-data-notice").textContent()).includes("Ukážkové obrázky"));
 await ctx.unroute("**/"+item.path);
 await ctx.unroute("**/assets/appstore/catalog.json");
 // Published exact names are used on home, product and news, with a stale-record fallback.
 const namesCatalog=JSON.parse(fs.readFileSync("assets/appstore/catalog.json","utf8"));
 const calc=namesCatalog.apps.jurajcalc,stamp=calc.locales.en||calc.locales.sk;
 const currentEn=calc.verifiedLocalizations.en[stamp.version];
 currentEn.name="Calculator Exact Fixture";
 calc.verifiedLocalizations.sk[stamp.version].name="Kalkulačka 2v1";
 await ctx.route("**/assets/appstore/catalog.json",r=>r.fulfill({json:namesCatalog}));
 await page.goto(root+"/?lang=en");
 await page.waitForFunction(()=>[...document.querySelectorAll(".catalog-card h3")].some(n=>n.textContent==="Calculator Exact Fixture"));
 await page.goto(root+"/apps/jurajcalc/?lang=en");
 await page.waitForFunction(()=>document.querySelector("[data-product] h1")?.textContent==="Calculator Exact Fixture");
 assert((await page.title()).startsWith("Calculator Exact Fixture"));
 await page.goto(root+"/news.html?lang=en");
 await page.waitForFunction(()=>document.querySelector('#news-filter option[value="jurajcalc"]')?.textContent==="Calculator Exact Fixture");
 await page.goto(root+"/support.html?lang=en&app=jurajcalc#support");
 await page.waitForFunction(()=>document.querySelector('#app option[value="Kalkulačka 2v1"]')?.textContent==="Calculator Exact Fixture");
 assert.equal(await page.locator("#app").inputValue(),"Kalkulačka 2v1");
 assert.equal(await page.locator("#contact-form").evaluate(f=>new FormData(f).get("aplikacia")),"Kalkulačka 2v1");
 currentEn.date="2000-01-01T00:00:00Z";
 await page.goto(root+"/apps/jurajcalc/?lang=en");
 await page.waitForFunction(()=>document.querySelector("[data-product] h1")?.textContent==="Kalkulačka 2v1");
 await ctx.unroute("**/assets/appstore/catalog.json");
 // Verified historical release: exact notes must be restored, not a missing-text placeholder.
 const historicalCatalog=JSON.parse(fs.readFileSync("assets/appstore/catalog.json","utf8"));
 const historic=historicalCatalog.apps["strazca-terminov"].verifiedLocalizations.sk["1.61.0"];
 await page.goto(root+"/apps/strazca-terminov/?lang=sk");
 await page.waitForFunction(notes=>document.querySelector("[data-history]")?.textContent.includes(notes),historic.notes);
 // Actual catalog: all available exact locales, or explicitly marked Slovak.
 const catalog=JSON.parse(fs.readFileSync("assets/appstore/catalog.json","utf8"));
 for(const [slug,app] of Object.entries(catalog.apps)){
   for(const l of active){
     const release=app.locales[l]||app.locales.sk;
     const exact=app.verifiedLocalizations?.[l]?.[release.version];
     const sk=app.verifiedLocalizations?.sk?.[release.version];
     const expected=exact||sk;
     if(!expected||expected.date!==release.date)continue;
     await page.goto(root+"/apps/"+slug+"/?lang="+l);
     await page.waitForFunction(({l,notes})=>document.documentElement.lang===l&&document.querySelector("[data-release-notes]")?.textContent.endsWith(notes),{l:tag(l),notes:expected.notes});
     const shown=await page.locator("[data-release-notes]").textContent();
     if(exact)assert.equal(shown,exact.notes);
     else assert.notEqual(shown,sk.notes);
     const media=app.verifiedMedia?.galleries;
     const current=v=>v?.version===release.version&&v?.date===release.date;
     const chosen=[l,"sk"].find(k=>current(media?.[k]));
     if(chosen){
       await page.waitForFunction(({chosen,images})=>{
         const g=document.querySelector("[data-gallery]");
         if(g?.dataset.mediaLanguage!==chosen)return false;
         const actual=[...g.querySelectorAll("img")];
         return actual.length===images.length&&actual.every((im,i)=>im.naturalWidth===images[i].width&&im.naturalHeight===images[i].height&&new URL(im.src).origin===location.origin&&new URL(im.src).pathname==="/"+images[i].path);
       },{chosen,images:media[chosen].images});
     }
   }
 }
 // Mock public cache: text must remain text, not executable markup.
 await ctx.route("**/assets/appstore/catalog.json",r=>r.fulfill({json:{schemaVersion:1,apps:{"lexdrive":{id:6794546464,name:"Lex Drive",verifiedLocalizations:{sk:{"9.9.9":{source:"app-store-connect",language:"sk",version:"9.9.9",date:"2026-11-01T00:00:00Z",notes:"<script>NOT EXECUTED</script>",description:"Demo"}}},locales:{sk:{version:"9.9.9",date:"2026-11-01T00:00:00Z",notes:"<script>NOT EXECUTED</script>",description:"Demo",minOS:"26.0",images:[],history:[{version:"9.9.9",date:"2026-11-01T00:00:00Z",notes:"Demo"}]}}}}}}));
 await page.goto(root+"/apps/lexdrive/?lang=sk");
 await page.waitForFunction(()=>document.querySelector("[data-version]").textContent.includes("9.9.9"));
 assert.equal(await page.locator("[data-release-notes]").textContent(),"<script>NOT EXECUTED</script>");
 assert.equal(await page.locator("[data-release-notes] script").count(),0);
 await page.goto(root+"/apps/lexdrive/?lang=en");
 await page.waitForFunction(()=>document.querySelector("[data-release-notes]").textContent.includes("Content available in Slovak only."));
 assert((await page.locator("[data-release-notes]").textContent()).includes("NOT EXECUTED"));
 assert.equal(await page.locator("[data-release-notes] script").count(),0);
 await page.goto(root+"/privacy.html?lang=sk#jurajcalc");
 await page.waitForFunction(()=>document.querySelector("#kalkulacka-2v1 details")?.open);
 assert.equal(await page.locator(".legal-card details[open]").count(),1);
 await page.locator(".privacy-controls button").first().click();
 assert.equal(await page.locator(".legal-card details[open]").count(),9);
 await page.locator(".privacy-controls button").last().click();
 assert.equal(await page.locator(".legal-card details[open]").count(),0);
 await ctx.close();
 const auto=await browser.newContext({locale:"de-DE",viewport:{width:390,height:844}});
 await auto.route("**/*",route=>route.request().url().startsWith(root)?route.continue():route.abort());
 const ap=await auto.newPage();
 await ap.goto(root+"/");
 await ap.waitForFunction(()=>document.documentElement.lang==="de");
 assert.equal(await ap.locator("#site-language").inputValue(),"auto");
 assert.equal(await ap.evaluate(()=>localStorage.getItem("ibajuraj-language")),null);
 await ap.goto(root+"/?lang=sk");
 await ap.waitForFunction(()=>localStorage.getItem("ibajuraj-language")==="sk");
 await ap.goto(root+"/");
 await ap.waitForFunction(()=>document.documentElement.lang==="sk");
 await ap.locator(".menu-toggle").click();
 await ap.locator("#site-language").selectOption("auto");
 await ap.waitForFunction(()=>document.documentElement.lang==="de"&&localStorage.getItem("ibajuraj-language")==="auto");
 await auto.close();
 console.log("Portal browser checks passed");
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
