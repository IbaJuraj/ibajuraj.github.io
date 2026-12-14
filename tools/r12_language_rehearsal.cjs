/* Offline R1.2 browser rehearsal. No live language activation or provider calls. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {createHash} = require('node:crypto');
const {deflateSync} = require('node:zlib');
const ROOT = path.resolve(__dirname, '..');
const ORIGIN = 'http://r12.invalid';
const json = file => JSON.parse(fs.readFileSync(file, 'utf8'));
const sameKeys = (a,b) => assert.deepEqual(Object.keys(a).sort(),Object.keys(b).sort());
const blob = bytes => createHash('sha1').update(`blob ${bytes.length}\0`).update(bytes).digest('hex');
function replaceOnce(s, pattern, replacement) {
  const matches = [...s.matchAll(new RegExp(pattern.source, pattern.flags.includes('g') ? pattern.flags : pattern.flags+'g'))];
  assert.equal(matches.length, 1, 'Expected one rehearsal anchor: '+pattern.source);
  return s.replace(pattern, replacement);
}
function prepare(root, stage, expansion=false) {
  const cfg = json(path.join(root,'assets/appstore/config.json'));
  const pending = Object.keys(cfg.languageProfile).filter(l=>cfg.languageProfile[l].webStatus==='pending');
  const active = Object.keys(cfg.languageProfile).filter(l=>cfg.languageProfile[l].webStatus==='active');
  const proposed=cfg.proposedStorefronts;
  sameKeys(Object.fromEntries(pending.map(l=>[l,1])),proposed);
  assert.equal(active.length+pending.length,Object.keys(cfg.languageProfile).length);
  assert(["sk","cs","en","de","pl","hu"].every(l=>active.includes(l)));
  assert(pending.every(l=>cfg.languageProfile[l].storefront===null));
  const all = [...active,...pending];
  const profile = Object.fromEntries(all.map(l=>{
    const p=cfg.languageProfile[l];
    return [l,{name:p.name,storefront:p.storefront||proposed[l],appleLanguage:p.appleLanguage,autoLabel:p.autoLabel,webTag:p.webTag,formatLocale:p.formatLocale,direction:p.direction,aliases:p.aliases}];
  }));
  const stageText = file=>fs.readFileSync(path.join(stage,file),'utf8');
  const ref = fs.readFileSync(path.join(stage,'locales/privacy-en.json'));
  const sourceBlob = blob(ref);
  const refPolicy=JSON.parse(ref);
  const policies={};
  const dictionaries={};
  for(const l of all.filter(l=>l!=='sk')){
    const ui=`locales/${l}.json`, privacy=`locales/privacy-${l}.json`;
    if(pending.includes(l)){
      assert(!fs.existsSync(path.join(stage,ui)) && !fs.existsSync(path.join(stage,privacy)), 'Pending locale leaked to public stage');
      const p=json(path.join(root,privacy));
      assert.deepEqual(p.review,{status:'draft',sourceBlob,translationApproved:false,privacyApproved:false});
      // Materialize the real runtime dictionaries in the disposable PRIVATE artifact only.
      // Draft approval metadata stays unchanged in committed source. Never feed this artifact to Pages.
      const {review,...renderable}=p;
      policies[l]=renderable;
      dictionaries[l]=json(path.join(root,ui));
      fs.copyFileSync(path.join(root,ui),path.join(stage,ui),fs.constants.COPYFILE_EXCL);
      fs.writeFileSync(path.join(stage,privacy),JSON.stringify(renderable),{flag:'wx'});
    }else{
      dictionaries[l]=json(path.join(stage,ui));
      policies[l]=json(path.join(stage,privacy));
    }
    sameKeys(policies[l].cards,refPolicy.cards);
  }
  // Private-only synthetic locales: no canonical registration or approval is written.
  const fixtureSources={};
  if(expansion){
    for(const [code,webTag,direction,base,storefront] of [
      ['pt-pt','pt-PT','ltr','pt','pt'],['ar','ar','rtl','en','ae'],['he','he','rtl','en','il'],['zh-hant','zh-Hant','ltr','en','tw']
    ]){
      if(all.includes(code))continue;
      all.push(code);fixtureSources[code]=base;
      const p={...profile[base],name:'TEST '+webTag,webTag,formatLocale:webTag,direction,aliases:[],appleLanguage:webTag,storefront};
      profile[code]=p;
      cfg.languageProfile[code]={...p,ascLocale:webTag};
      const d=JSON.parse(JSON.stringify(dictionaries[base]));
      if(code==='ar')d.meta.languageLabel='اختبار';
      if(code==='he')d.meta.languageLabel='בדיקה';
      dictionaries[code]=d;policies[code]=JSON.parse(JSON.stringify(policies[base]));
      fs.writeFileSync(path.join(stage,'locales/'+code+'.json'),JSON.stringify(d),{flag:'wx'});
      fs.writeFileSync(path.join(stage,'locales/privacy-'+code+'.json'),JSON.stringify(policies[code]),{flag:'wx'});
    }
  }
  assert(!fs.existsSync(path.join(stage,'locales/auxiliary-source.json')));
  assert(!fs.existsSync(path.join(stage,'locales/auxiliary-pending.json')));
  // Materialize both generated registry projections and the auxiliary locale records.
  // All runtime behavior (detection, BCP47, links, help notice) now lives in the actual JS sources.
  for(const name of ['i18n.js','link-i18n.js']){
    let source=stageText(name);
    source=replaceOnce(source,/^  const LANGUAGE_PROFILE = \{[^\n]*\};$/m,()=>`  const LANGUAGE_PROFILE = ${JSON.stringify(profile)};`);
    if(name==='link-i18n.js'){
      const auxMatch=source.match(/const data=(\{[^\n]*\});/);
      assert(auxMatch);
      const aux=json(path.join(root,'locales/auxiliary-source.json'));
      for(const code of Object.keys(JSON.parse(auxMatch[1])))assert.deepEqual(JSON.parse(auxMatch[1])[code],aux[code]);
      for(const [code,base] of Object.entries(fixtureSources))aux[code]=JSON.parse(JSON.stringify(aux[base]));
      sameKeys(aux,Object.fromEntries(all.filter(l=>l!=='sk').map(l=>[l,1])));
      source=replaceOnce(source,/const data=\{[^\n]*\};/,()=>`const data=${JSON.stringify(aux)};`);
    }
    fs.writeFileSync(path.join(stage,name),source);
  }
  return {cfg,pending,active,all,profile,policies,dictionaries,sourceBlob,fixtureSources};
}
// A real PNG fixture with deterministic distinct content identity per locale/app.
function pngFixture(label){
  const chunk=(type,data)=>{
    const payload=Buffer.concat([Buffer.from(type,'ascii'),data]);
    let crc=0xffffffff;
    for(const byte of payload){crc^=byte;for(let i=0;i<8;i++)crc=(crc>>>1)^((crc&1)?0xedb88320:0);}
    const header=Buffer.alloc(4),footer=Buffer.alloc(4);
    header.writeUInt32BE(data.length);footer.writeUInt32BE((crc^0xffffffff)>>>0);
    return Buffer.concat([header,payload,footer]);
  };
  const header=Buffer.alloc(13);header.writeUInt32BE(240,0);header.writeUInt32BE(480,4);header[8]=8; // grayscale
  const pixels=Buffer.alloc(241*480,127);
  for(let y=0;y<480;y++)pixels[y*241]=0;
  return Buffer.concat([Buffer.from('89504e470d0a1a0a','hex'),chunk('IHDR',header),chunk('tEXt',Buffer.from('Fixture\0'+label,'ascii')),chunk('IDAT',deflateSync(pixels)),chunk('IEND',Buffer.alloc(0))]);
}
function catalogFixture(plan){
  const version='9.9.9',date='2026-01-01T00:00:00Z';
  const media=new Map();const apps={};
  for(const a of plan.cfg.apps){
    const stamp={version,date};
    const entry={id:a.id,name:a.name,locales:{},verifiedLocalizations:{},verifiedMedia:{galleries:{}}};
    for(const l of plan.all){
      // Lex Drive has only a Slovak record; Wallet gets stale non-Slovak galleries.
      if(a.slug==='lexdrive' && l!=='sk')continue;
      // Exercise published text/media independently of available regions.
      if(!['strazca-terminov','penazenka-kariet'].includes(a.slug)||['sk','cs'].includes(l))
        entry.locales[l]={...stamp,minOS:'26.0',images:[],history:[]};
      entry.verifiedLocalizations[l]={[version]:{...stamp,source:'app-store-connect',language:l,notes:`FIXTURE ${l} ${a.slug}`,description:`FIXTURE ${l} ${a.slug}`,name:`Name ${l} ${a.slug}`}};
      const image=pngFixture(a.slug+':'+l);
      const digest=createHash('sha256').update(image).digest('hex');
      const imagePath=`assets/appstore/verified-media/${a.slug}/${digest}.png`;
      entry.verifiedMedia.galleries[l]={...stamp,version:a.slug==='penazenka-kariet'&&l!=='sk'?'0.0.1':version,source:'app-store-connect',language:l,method:'asset-library',images:[{path:imagePath,sha256:digest,width:240,height:480}]};
      media.set('/'+imagePath,{body:image,contentType:'image/png'});
    }
    apps[a.slug]=entry;
  }
  return {catalog:{schemaVersion:1,apps},media};
}
async function run(browser, plan, stage){
  const fixture=catalogFixture(plan);
  let checks=0;
  const blocked=[];
  async function context(locale,width,scheme){
    const ctx=await browser.newContext({locale,viewport:{width,height:844},colorScheme:scheme,serviceWorkers:'block'});
    await ctx.route('**/*',async route=>{
      const req=route.request(),u=new URL(req.url());
      if(u.origin!==ORIGIN || req.method()!=='GET'){
        blocked.push({external:u.origin!==ORIGIN,method:req.method()});
        return route.abort();
      }
      if(u.pathname==='/assets/appstore/catalog.json')return route.fulfill({json:fixture.catalog});
      if(fixture.media.has(u.pathname))return route.fulfill(fixture.media.get(u.pathname));
      const relative=u.pathname.endsWith('/')?u.pathname+'index.html':u.pathname;
      const file=path.resolve(stage,'.'+relative);
      if(!file.startsWith(stage+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile())return route.fulfill({status:404,body:'Not found'});
      return route.fulfill({path:file});
    });
    return ctx;
  }
  const tag=l=>plan.profile[l].webTag;
  const open=async(page,route,lang)=>{
    await page.goto(ORIGIN+route,{waitUntil:'domcontentloaded'});
    await page.waitForFunction(({tag,dir})=>document.documentElement.lang===tag&&document.documentElement.dir===dir,{tag:tag(lang),dir:plan.profile[lang].direction});
    if(!route.startsWith('/invite.html')&&!route.startsWith('/card/')){
      await page.locator('#site-language').waitFor({state:'attached'});
      await page.waitForFunction(l=>window.IbaJurajI18n?.language===l,lang);
    }
    const geometry=await page.evaluate(()=>{
      const root=document.documentElement;
      const width=root.clientWidth;
      const overflow=root.scrollWidth>innerWidth+2;
      const offenders=overflow?[...document.querySelectorAll('body *')].filter(n=>{
        const r=n.getBoundingClientRect();return r.width>0&&r.height>0&&(r.left<-2||r.right>width+2);
      }).slice(0,20).map(n=>{
        const r=n.getBoundingClientRect(),s=getComputedStyle(n);
        return {tag:n.tagName,id:n.id,classes:typeof n.className==='string'?n.className:'',left:Math.round(r.left),right:Math.round(r.right),width:Math.round(r.width),position:s.position,overflowX:s.overflowX};
      }):[];
      return {viewport:innerWidth,client:width,scroll:root.scrollWidth,direction:root.dir,overflow,offenders};
    });
    assert(!geometry.overflow,'Overflow '+lang+' '+route+' '+JSON.stringify(geometry));
    checks++;
  };
  for(const l of plan.all){
    for(const [width,scheme] of [[390,'light'],[1440,'dark']]){
      const locale=plan.cfg.languageProfile[l].ascLocale;
      const ctx=await context(locale,width,scheme);
      try{
        const page=await ctx.newPage();
        await open(page,'/?lang=auto',l);
        await page.locator('#site-language').waitFor({state:'attached'});
        assert.equal(await page.locator('#site-language option').count(),plan.all.length+1);
        assert.equal(await page.locator('#site-language').inputValue(),'auto');
        assert.equal(await page.locator('link[hreflang]').count(),plan.all.length+1);
        assert.equal(await page.locator('link[hreflang="'+tag(l)+'"]').count(),1);
        const formatting=await page.evaluate(locale=>{
          const i=window.IbaJurajI18n,n=1234.5;
          return i.formatNumber(n)===new Intl.NumberFormat(locale).format(n)
            && i.formatDate('2026-01-02T00:00:00Z')===new Intl.DateTimeFormat(locale,{dateStyle:'medium',timeZone:'UTC'}).format(new Date('2026-01-02T00:00:00Z'))
            && i.pluralCategory(2)===new Intl.PluralRules(locale).select(2)
            && i.formatPlural(2,{other:'{count}'})===i.formatNumber(2);
        },plan.profile[l].formatLocale);
        assert(formatting,'Locale formatting '+l);
        if(width===390)await page.locator('.menu-toggle').click();
        await page.locator('#site-language').selectOption(l);
        await page.waitForFunction(v=>new URL(location.href).searchParams.get('lang')===v&&localStorage.getItem('ibajuraj-language')===v,l);
        await open(page,'/news.html',l);
        await page.locator('.news-item').first().waitFor({state:'attached'});
        const policyKey='Oznámenia o nových verziách v kanáli Telegram sú publikované v slovenčine.';
        assert.equal((await page.locator('[data-news-language]').textContent()).trim(),l==='sk'?policyKey:plan.dictionaries[l].strings[policyKey]);
        await open(page,'/support.html?app=lexdrive&type=technical#support',l);
        assert.equal(await page.locator('#additional-support-languages').count(),0);
        assert.equal(await page.locator('#app').inputValue(),'Lex Drive');
        assert.equal(await page.locator('#message-type').inputValue(),'Technický problém');
        assert.equal(await page.locator('#email').getAttribute('required'),null);
        // Keep the invisible anti-spam input within the form, including RTL.
        assert(await page.locator('#contact-form').evaluate(f=>{
          const h=f.querySelector('input[name="_gotcha"]'),r=h.getBoundingClientRect(),fr=f.getBoundingClientRect(),s=getComputedStyle(h);
          return h.type==='text'&&!h.disabled&&h.tabIndex===-1&&h.getAttribute('aria-hidden')==='true'
            && s.opacity==='0'&&s.pointerEvents==='none'&&r.width<=1&&r.height<=1
            && r.left>=fr.left-2&&r.right<=fr.right+2&&r.top>=fr.top-2&&r.bottom<=fr.bottom+2
            && new FormData(f).get('_gotcha')==='';
        }),'Honeypot layout/submission semantics '+l+' '+width);
        await page.locator('#message').fill('Synthetic offline support message');
        assert(await page.locator('#contact-form').evaluate(f=>f.querySelector('#email').checkValidity()&&!new FormData(f).get('email')));
        // Never submit the form.
        await open(page,'/privacy.html?lang='+l,l);
        await page.locator('.privacy-controls').waitFor({state:'visible'});
        await page.locator('.privacy-controls button').first().click();
        assert.equal(await page.locator('.legal-card details[open]').count(),9);
        if(l!=='sk'){
          assert(await page.evaluate(policy=>Object.entries(policy.cards).every(([id,c])=>{
            const el=document.getElementById(id);if(!el)return false;
            // The runtime rewrites internal support links to preserve the explicit language.
            // Reproduce only that intended rewrite in expected HTML; do not ignore href differences.
            const normalize=html=>{
              const d=document.createElement('div');d.innerHTML=html;
              for(const a of d.querySelectorAll('a[href]')){
                const raw=a.getAttribute('href'),u=new URL(raw,location.href);
                if(u.origin===location.origin&&u.pathname==='/support.html'&&!raw.startsWith('#')){
                  u.searchParams.set('lang',window.IbaJurajI18n.language);a.href=u.toString();
                }
              }
              return d.innerHTML;
            };
            return el.querySelector('h2').textContent===c.title&&['paragraphs','items'].every((field,i)=>{
              const actual=[...el.querySelectorAll(i?'li':'p')].map(n=>n.innerHTML);
              const expected=(c[field]||[]).map(normalize);
              return JSON.stringify(actual)===JSON.stringify(expected);
            });
          }),plan.policies[l]),'Privacy render parity '+l);
        }
        await page.locator('#site-appearance').selectOption(scheme==='dark'?'light':'dark');
        assert.equal(await page.locator('html').getAttribute('data-theme'),scheme==='dark'?'light':'dark');
        for(const a of plan.cfg.apps){
          await open(page,`/apps/${a.slug}/?lang=${l}`,l);
          const expected=a.slug==='lexdrive'?'sk':l;
          const gallery=a.slug==='penazenka-kariet'?'sk':expected;
          await page.waitForFunction(x=>document.querySelector('[data-release-notes]')?.textContent.includes(x),`FIXTURE ${expected} ${a.slug}`);
          await page.waitForFunction(x=>document.querySelector('[data-product] h1')?.textContent===x,`Name ${expected} ${a.slug}`);
          const item=fixture.catalog.apps[a.slug].verifiedMedia.galleries[gallery].images[0];
          // WebKit can reset image readiness when a previously loaded image is attached.
          // Require the final DOM to be fully loaded and exactly match the fixture, not merely a language marker.
          try{
            await page.waitForFunction(({gallery,item})=>{
              const g=document.querySelector('[data-gallery]');
              const images=g?[...g.querySelectorAll('img')]:[];
              return !!g && g.dataset.storeGallery==='true' && g.dataset.mediaLanguage===gallery && !g.hidden && images.length===1 && images.every(n=>n.complete&&n.naturalWidth===item.width&&n.naturalHeight===item.height&&new URL(n.src).origin===location.origin&&new URL(n.src).pathname==='/'+item.path);
            },{gallery,item},{timeout:15000});
          }catch(error){
            const state=await page.evaluate(()=>{const g=document.querySelector('[data-gallery]');return {language:g?.dataset.mediaLanguage,hidden:g?.hidden,images:[...(g?.querySelectorAll('img')||[])].map(n=>({path:new URL(n.src).pathname,complete:n.complete,width:n.naturalWidth,height:n.naturalHeight}))};});
            throw new Error('Gallery readiness '+l+' '+width+' '+scheme+' '+a.slug+' expected '+gallery+' '+item.path+' state '+JSON.stringify(state),{cause:error});
          }
          const stores=await page.locator('a[href*="apps.apple.com/"]').evaluateAll(nodes=>nodes.map(n=>new URL(n.href).pathname.split('/')[1]));
          const storeLang=['strazca-terminov','penazenka-kariet'].includes(a.slug)&&!['sk','cs'].includes(l)?'sk':expected;
          assert(stores.includes(plan.profile[storeLang].storefront),'Storefront fallback '+l+' '+a.slug);
        }
        await open(page,'/invite.html?lang='+l,l);
        assert.equal(await page.locator('#invalid-note').isVisible(),true);
        await open(page,'/invite.html?lang='+l+'&code=ST-0000-0000-0000-0000',l);
        assert.equal(await page.locator('#invite-code').textContent(),'ST-0000-0000-0000-0000');
        assert.equal(await page.locator('#valid-actions').isVisible(),true);
        const auxStore=plan.profile[['sk','cs'].includes(l)?l:'sk'].storefront;
        await page.waitForFunction(store=>new URL(document.querySelector('#app-store').href).pathname.split('/')[1]===store,auxStore);
        // Decode synthetic data locally, never open an app or copy/send a code.
        await open(page,'/card/?lang='+l,l);
        assert.equal(await page.locator('#content .error').count(),1);
        const payload=Buffer.from(JSON.stringify({v:1,s:'Synthetic store',n:'Synthetic card',p:'000000009876'})).toString('base64url');
        await open(page,'/card/?lang='+l+'&rehearsal=valid#v1.'+payload,l);
        assert.equal(await page.locator('#content .error').count(),0);
        assert.deepEqual(await page.locator('#content .value').allTextContents(),['Synthetic store','Synthetic card','•••• 9876']);
        await page.waitForFunction(store=>new URL(document.querySelector('#store').href).pathname.split('/')[1]===store,auxStore);
      }finally{await ctx.close();}
    }
  }
  assert.equal(checks,plan.all.length*2*12,'Incomplete locale/page matrix');
  assert(!blocked.some(r=>r.method!=='GET'),'Unexpected non-GET request attempted');
  return {checks,blocked:blocked.length,nonGetAttempts:0,appleWrites:0,formSubmissions:0,activationAuthorized:false};
}
async function main(){
  // Read only committed HEAD; stage outside the repository. No server, no credential use.
  execFileSync('git',['-C',ROOT,'diff','--quiet','HEAD','--']);
  execFileSync('python3',[path.join(ROOT,'tools/language_profile.py')],{cwd:ROOT,stdio:'pipe'});
  const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'ibajuraj-r12-'));
  const stage=path.join(tmp,'private-candidate');
  let browser;
  try{
    execFileSync('python3',[path.join(ROOT,'tools/stage_public_site.py'),'--output',stage],{cwd:ROOT,stdio:'pipe'});
    const plan=prepare(ROOT,stage,process.argv.includes('--expansion-fixtures'));
    const engine=process.env.PORTAL_BROWSER==='webkit'?'webkit':'chromium';
    browser=await require('playwright')[engine].launch({headless:true});
    const result=await run(browser,plan,stage);
    console.log(JSON.stringify({scope:'R1.2 materialized private candidate; synthetic ASC/media',engine,sourceBlob:plan.sourceBlob,active:plan.active.length,pending:plan.pending.length,syntheticLocales:Object.keys(plan.fixtureSources),...result},null,2));
  }finally{
    if(browser)await browser.close();
    fs.rmSync(tmp,{recursive:true,force:true});
  }
}
module.exports={prepare,catalogFixture,replaceOnce,blob,pngFixture};
if(require.main===module)main().catch(e=>{console.error(e);process.exitCode=1;});
