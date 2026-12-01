const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const root="http://127.0.0.1:8765";
const screenshots="portal-preview";
const routes=["/","/apps/strazca-terminov/","/apps/lexdrive/","/apps/jurajcalc/","/apps/penazenka-kariet/","/news.html","/support.html","/privacy.html","/404.html","/invite.html","/card/"];
(async()=>{
 const browser=await chromium.launch({headless:true});
 fs.mkdirSync(screenshots,{recursive:true});
 try{
 for(const width of [320,390,768,1440]){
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
       if(route==="/")assert.equal(await page.locator("[data-gallery]").count(),0);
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
 for(const lang of ["sk","cs","en","de","pl","hu"]){
   await page.goto(root+"/apps/lexdrive/?lang="+lang);
   await page.waitForFunction(l=>document.documentElement.lang===l,lang);
   await page.locator("#site-language").waitFor({state:"attached"});
   assert.equal(await page.locator("#site-language").inputValue(),lang);
 }
 await page.goto(root+"/index.html?app=strazca-terminov&type=technical#support");
 assert(await page.locator("#legacy-support-form").evaluate(n=>n.open));
 assert.equal(await page.locator("#app").inputValue(),"Strážca Termínov");
 await page.goto(root+"/support.html?app=lexdrive&type=suggestion#support");
 assert.equal(await page.locator("#app").inputValue(),"Lex Drive");
 assert.equal(await page.locator("#message-type").inputValue(),"Návrh na zlepšenie");
 await page.locator("#message").fill("Test support message");
 assert.equal(await page.locator("#message-count").textContent(),"20 / 2000");
 assert.equal(await page.locator("#app-version").count(),1);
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
 // Actual catalog: all available exact locales, or explicitly marked Slovak.
 const catalog=JSON.parse(fs.readFileSync("assets/appstore/catalog.json","utf8"));
 for(const [slug,app] of Object.entries(catalog.apps)){
   for(const l of ["sk","cs","en","de","pl","hu"]){
     const release=app.locales[l]||app.locales.sk;
     const exact=app.verifiedLocalizations?.[l]?.[release.version];
     const sk=app.verifiedLocalizations?.sk?.[release.version];
     const expected=exact||sk;
     if(!expected||expected.date!==release.date)continue;
     await page.goto(root+"/apps/"+slug+"/?lang="+l);
     await page.waitForFunction(({l,notes})=>document.documentElement.lang===l&&document.querySelector("[data-release-notes]")?.textContent.endsWith(notes),{l,notes:expected.notes});
     const shown=await page.locator("[data-release-notes]").textContent();
     if(exact)assert.equal(shown,exact.notes);
     else assert.notEqual(shown,sk.notes);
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
