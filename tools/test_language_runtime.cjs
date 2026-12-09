/* Offline tests of the exact generated runtime in both real entry points. */
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const root=path.resolve(__dirname,"..");
const read=p=>fs.readFileSync(path.join(root,p),"utf8");
const profileSource=/^  const LANGUAGE_PROFILE = (\{[^\n]*\});$/m;
const runtimeSource=/^  \/\/ BEGIN GENERATED LANGUAGE RUNTIME\n[\s\S]*?^  \/\/ END GENERATED LANGUAGE RUNTIME$/m;
const portal=read("i18n.js"),link=read("link-i18n.js");
const profile=JSON.parse(portal.match(profileSource)[1]);
assert.deepEqual(JSON.parse(link.match(profileSource)[1]),profile);
const runtime=portal.match(runtimeSource)[0];
assert.equal(link.match(runtimeSource)[0],runtime);
const cfg=JSON.parse(read("assets/appstore/config.json"));
const fields=["name","storefront","appleLanguage","autoLabel","webTag","formatLocale","direction","aliases"];
assert.deepEqual(profile,Object.fromEntries(Object.entries(cfg.languageProfile).filter(([_,p])=>p.webStatus==="active").map(([k,p])=>[k,Object.fromEntries(fields.map(f=>[f,p[f]]))])));
function boot(registry){
  const source="const LANGUAGE_PROFILE = "+JSON.stringify(registry)+";\n"+runtime+"\n({normalizeLanguage,resolvePreference,profileFor,applyLanguageMetadata,localeFormat,pluralText});";
  return vm.runInNewContext(source,{}, {timeout:1000});
}
const a=boot(profile);
assert.equal(a.normalizeLanguage("cz"),"cs");
assert.equal(a.normalizeLanguage("EN_us"),"en");
assert.equal(a.normalizeLanguage("en-GB"),Object.hasOwn(profile,"en-gb")?"en-gb":"en");
for(const invalid of ["../sk","__proto__","constructor","<script>","a".repeat(90),"sk?x=1"])assert.equal(a.normalizeLanguage(invalid),null);
assert.equal(a.resolvePreference("sk","en",["de-DE"]).language,"sk");
assert.equal(a.resolvePreference("invalid","cs",["de-DE"]).language,"cs");
assert.equal(a.resolvePreference("auto","sk",["de-DE"]).language,"de");
assert.equal(a.resolvePreference(null,null,["xx-ZZ","en-US"]).language,"en");
for(const [code,row] of Object.entries(profile)){
  assert.equal(a.normalizeLanguage(code),code);
  assert.equal(a.normalizeLanguage(row.webTag),code);
  const target={};a.applyLanguageMetadata(target,code);
  assert.equal(target.lang,row.webTag);assert.equal(target.dir,row.direction);
}
const expanded=JSON.parse(JSON.stringify(profile));
for(const [code,tag,dir] of [["pt","pt-BR","ltr"],["pt-pt","pt-PT","ltr"],["ar","ar","rtl"],["he","he","rtl"],["zh-hant","zh-Hant","ltr"]]){
  if(!Object.hasOwn(expanded,code))expanded[code]={...profile.en,name:"TEST "+tag,webTag:tag,formatLocale:tag,direction:dir,aliases:[],appleLanguage:tag};
}
const b=boot(expanded);
assert.equal(b.normalizeLanguage("pt-BR"),"pt");
assert.equal(b.normalizeLanguage("pt-PT"),"pt-pt");
assert.equal(b.normalizeLanguage("zh-Hant-HK"),Object.hasOwn(expanded,"zh-hant-hk")?"zh-hant-hk":"zh-hant");
assert.equal(b.normalizeLanguage("he-IL"),Object.hasOwn(expanded,"he-il")?"he-il":"he");
for(const code of ["ar","he","pt-pt","zh-hant"]){
  const row=expanded[code],target={};b.applyLanguageMetadata(target,code);
  assert.equal(target.lang,row.webTag);assert.equal(target.dir,row.direction);
  const options={dateStyle:"medium",timeZone:"UTC"},stamp="2026-01-02T00:00:00Z";
  assert.equal(b.localeFormat(code,"date",stamp,options),new Intl.DateTimeFormat(row.formatLocale,options).format(new Date(stamp)));
  assert.equal(b.localeFormat(code,"number",1234.5),new Intl.NumberFormat(row.formatLocale).format(1234.5));
  const currency={style:"currency",currency:"EUR"};
  assert.equal(b.localeFormat(code,"number",1234.5,currency),new Intl.NumberFormat(row.formatLocale,currency).format(1234.5));
  for(const n of [0,1,2,3,11,101]){
    const category=new Intl.PluralRules(row.formatLocale).select(n);
    assert.equal(b.localeFormat(code,"plural",n),category);
    assert.equal(b.pluralText(code,n,{[category]:"{count} fixture",other:"{count} fixture"}),new Intl.NumberFormat(row.formatLocale).format(n)+" fixture");
  }
}
assert.equal(b.localeFormat("ar","date","bad"),"");
assert.equal(b.localeFormat("ar","number",Infinity),"");
assert.equal(b.localeFormat("ar","plural",NaN),"other");
assert.equal(b.pluralText("ar",2,{other:"{count}"}),b.localeFormat("ar","number",2));
const collision={...expanded,"qaa":{...expanded.en,webTag:"qaa",aliases:["cz"]}};
assert.throws(()=>boot(collision),/Ambiguous language projection/);
for(const count of [30,50,80]){
  if(Object.keys(expanded).length>count)continue;
  const scale={...expanded};
  for(let i=0;Object.keys(scale).length<count;i++){
    const code="q"+String.fromCharCode(97+Math.floor(i/26),97+i%26);
    if(!Object.hasOwn(scale,code))scale[code]={...profile.en,webTag:code,aliases:[]};
  }
  const api=boot(scale);
  assert.equal(Object.keys(scale).length,count);
  for(const code of Object.keys(scale))assert.equal(api.normalizeLanguage(code),code);
}
console.log(JSON.stringify({languageRuntime:"PASS",active:Object.keys(profile).length,syntheticVariants:4,capacity:[30,50,80],providerCalls:0,activationAuthorized:false}));
