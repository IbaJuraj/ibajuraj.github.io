#!/usr/bin/env python3
"""Language configuration and readiness; no network, writes, translation or activation."""
import hashlib
import json
import re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
FIELDS = {"name","ascLocale","storefront","appleLanguage","autoLabel","webStatus","mappingEvidence","webTag","formatLocale","direction","aliases"}
PUBLIC_FIELDS = ("name","storefront","appleLanguage","autoLabel","webTag","formatLocale","direction","aliases")
MAX_LANGUAGES = 80
# Supported BCP 47 language[-Script][-REGION] subset. Internal keys are URL/path-safe lowercase.
WEB_TAG = re.compile(r"[a-z]{2,3}(?:-[A-Z][a-z]{3})?(?:-(?:[A-Z]{2}|[0-9]{3}))?")
WEB_KEY = re.compile(r"[a-z]{2,3}(?:-[a-z]{4})?(?:-(?:[a-z]{2}|[0-9]{3}))?")
BASELINE_ACTIVE = frozenset({"sk","cs","en","de","pl","hu"})
CODE = re.compile(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,2}")
POLICY_KEYS = ["Oznámenia o nových verziách v kanáli Telegram sú publikované v slovenčine.","Otázky môžete posielať v ľubovoľnom jazyku. Budeme sa snažiť odpovedať vo vašom jazyku.","Správy v diskusnej skupine môžu vidieť aj ostatní členovia. Nezverejňujte osobné ani citlivé údaje.","Ďalšie jazyky podpory","Obsah je dostupný iba v slovenčine.","Screenshoty z App Store","Screenshoty z App Store – slovenská lokalizácia","Ukážkové obrázky webu obsahujú ukážkové údaje; jazyk nemusí zodpovedať zvolenému jazyku."]

def load_profile(root=ROOT):
    cfg=json.loads((root/"assets/appstore/config.json").read_text(encoding="utf-8"))
    profiles=cfg.get("languageProfile")
    if not isinstance(profiles,dict) or not profiles or len(profiles)>MAX_LANGUAGES:
        raise ValueError("Invalid language profile")
    seen=set()
    aliases={}
    web_tags=set()
    for lang,p in profiles.items():
        if not WEB_KEY.fullmatch(lang) or not isinstance(p,dict) or set(p)!=FIELDS:
            raise ValueError("Invalid language profile entry")
        if any(not isinstance(p[k],str) or not p[k].strip() or len(p[k])>100 for k in FIELDS-{"storefront","aliases"}):
            raise ValueError("Invalid profile text")
        if (not CODE.fullmatch(p["ascLocale"]) or p["ascLocale"].lower() in seen
                or not CODE.fullmatch(p["appleLanguage"])):
            raise ValueError("Ambiguous exact locale mapping")
        seen.add(p["ascLocale"].lower())
        if (not WEB_TAG.fullmatch(p["webTag"]) or not WEB_TAG.fullmatch(p["formatLocale"])
                or p["webTag"].lower() in web_tags or p["direction"] not in ("ltr","rtl")):
            raise ValueError("Invalid web locale metadata")
        web_tags.add(p["webTag"].lower())
        extra=p["aliases"]
        if (not isinstance(extra,list) or len(extra)>12
                or any(not isinstance(a,str) or not CODE.fullmatch(a) for a in extra)
                or len({a.lower() for a in extra})!=len(extra)):
            raise ValueError("Invalid language aliases")
        for alias in (lang,p["webTag"],*extra):
            key=alias.lower()
            if key in aliases and aliases[key]!=lang:
                raise ValueError("Ambiguous language alias")
            aliases[key]=lang
        if p["webStatus"]=="active":
            if not isinstance(p["storefront"],str) or not re.fullmatch(r"[a-z]{2}",p["storefront"]):
                raise ValueError("Active web language requires explicit storefront")
        elif p["webStatus"]!="pending" or p["storefront"] is not None:
            raise ValueError("Pending web language cannot configure public lookup")
    pending={k for k,v in profiles.items() if v["webStatus"]=="pending"}
    proposed=cfg.get("proposedStorefronts")
    if (not isinstance(proposed,dict) or set(proposed)!=pending or
            any(not isinstance(v,str) or not re.fullmatch(r"[a-z]{2}",v) for v in proposed.values())):
        raise ValueError("Invalid pending storefront proposals")
    active={k:v for k,v in profiles.items() if v["webStatus"]=="active"}
    if "sk" not in active or active["sk"]["ascLocale"]!="sk" or active["sk"]["storefront"]!="sk":
        raise ValueError("Slovak release source must remain explicit")
    approvals=cfg.get("activationApprovals")
    if (not isinstance(approvals,dict) or not BASELINE_ACTIVE<=set(active) or
            set(approvals)!=set(active)-BASELINE_ACTIVE):
        raise ValueError("New active locale requires explicit approval record")
    if cfg["storefronts"]!={k:v["storefront"] for k,v in active.items()}:
        raise ValueError("Storefront projection differs from language profile")
    for app in cfg["apps"]:
        ev=app.get("uiLanguageEvidence",{})
        if ev.get("status")=="source-inventory":
            ls=ev.get("languages")
            if not isinstance(ls,list) or not ls or len(set(ls))!=len(ls) or not set(ls)<=set(profiles):
                raise ValueError("Unregistered source UI language")
            if not re.fullmatch(r"[a-f0-9]{64}",ev.get("sha256","")) or not ev.get("version") or not ev.get("revision"):
                raise ValueError("Missing source language evidence identity")
        elif ev.get("status")!="unknown" or not ev.get("reason"):
            raise ValueError("Missing app UI language evidence")
    return cfg

def active_asc_languages(cfg=None):
    if cfg is None:cfg=load_profile()
    return {k:v["ascLocale"] for k,v in cfg["languageProfile"].items() if v["webStatus"]=="active"}

def browser_projection(cfg=None):
    if cfg is None:cfg=load_profile()
    return {k:{field:v[field] for field in PUBLIC_FIELDS} for k,v in cfg["languageProfile"].items() if v["webStatus"]=="active"}

def observed_locale_inventory(rows,cfg=None):
    """Report codes from an existing complete ASC GET only. Never activate a locale."""
    if cfg is None:cfg=load_profile()
    active=active_asc_languages(cfg)
    reverse={v["ascLocale"]:k for k,v in cfg["languageProfile"].items()}
    seen=set()
    for row in rows:
        if not isinstance(row,dict) or row.get("type")!="appStoreVersionLocalizations":
            raise ValueError("Unexpected localization resource")
        code=row.get("attributes",{}).get("locale")
        if not isinstance(code,str) or not CODE.fullmatch(code) or code in seen:
            raise ValueError("Invalid or duplicate ASC locale inventory")
        seen.add(code)
    return {"observedActive":sorted(k for k,v in active.items() if v in seen),
            "missingActive":sorted(k for k,v in active.items() if v not in seen),
            "observedPendingWeb":sorted(reverse[v] for v in seen if v in reverse and reverse[v] not in active),
            "unmappedASC":sorted(seen-set(reverse))}

def privacy_source_blob(path):
    """Git blob identity of the exact source text, not a security or approval claim."""
    raw=Path(path).read_bytes()
    return hashlib.sha1(b"blob "+str(len(raw)).encode("ascii")+b"\0"+raw,usedforsecurity=False).hexdigest()


def privacy_draft_valid(reference, data, source_blob):
    """Check pending-only draft provenance, shape and exact safe link markup."""
    if not isinstance(data,dict) or set(data)!={"hero","cards","review"}:
        return False
    review=data["review"]
    if (not isinstance(review,dict) or set(review)!={"status","sourceBlob","translationApproved","privacyApproved"}
            or review["status"]!="draft" or review["sourceBlob"]!=source_blob
            or review["translationApproved"] is not False or review["privacyApproved"] is not False):
        return False
    anchor=re.compile(r"(<a\b[^<>]*>)([^<>]+)</a>")
    def plain(value):
        return isinstance(value,str) and bool(value.strip()) and not re.search(r"[<>§]",value)
    def paragraph(expected,actual):
        if not isinstance(actual,str) or not actual.strip() or actual==expected:
            return False
        if [m.group(1) for m in anchor.finditer(actual)]!=[m.group(1) for m in anchor.finditer(expected)]:
            return False
        if any(not m.group(2).strip() for m in anchor.finditer(actual)):
            return False
        return plain(anchor.sub("link",actual))
    hero=data["hero"]
    if not isinstance(hero,dict) or set(hero)!=set(reference["hero"]) or not all(plain(v) for v in hero.values()):
        return False
    cards=data["cards"]
    if not isinstance(cards,dict) or set(cards)!=set(reference["cards"]):
        return False
    for card,expected in reference["cards"].items():
        actual=cards[card]
        if not isinstance(actual,dict) or set(actual)!=set(expected) or not plain(actual["title"]):
            return False
        for field in ("paragraphs","items"):
            if field not in expected:
                continue
            values=actual[field]
            if (not isinstance(values,list) or len(values)!=len(expected[field])
                    or not all(paragraph(s,t) for s,t in zip(expected[field],values))):
                return False
    return True


def activation_identity(root, lang, cfg, aux):
    """Fingerprint reviewed source files; this is not itself an approval."""
    profile=cfg["languageProfile"][lang]
    return {
        "canonicalSkBlob":privacy_source_blob(root/"privacy.html"),
        "sourceBlob":privacy_source_blob(root/"locales/privacy-en.json"),
        "privacyBlob":privacy_source_blob(root/f"locales/privacy-{lang}.json"),
        "uiBlob":privacy_source_blob(root/f"locales/{lang}.json"),
        "auxSha256":hashlib.sha256(json.dumps(aux[lang],ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8")).hexdigest(),
        "ascLocale":profile["ascLocale"],
        "storefront":profile["storefront"],
        "profileSha256":hashlib.sha256(json.dumps(profile,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8")).hexdigest(),
    }


AUX_SOURCE = "locales/auxiliary-source.json"
AUX_PATTERN = re.compile(r"^  const data=(\{[^\n]*\});$",re.M)

def auxiliary_source(root=ROOT,cfg=None):
    """Canonical private dictionary; runtime contains approved active entries only."""
    if cfg is None:cfg=load_profile(root)
    source=json.loads((root/AUX_SOURCE).read_text(encoding="utf-8"))
    active=set(active_asc_languages(cfg))-{"sk"}
    known=set(cfg["languageProfile"])-{"sk"}
    if not isinstance(source,dict) or not active<=set(source)<=known:
        raise ValueError("Invalid auxiliary source inventory")
    return source

def auxiliary_projection(root=ROOT,cfg=None):
    if cfg is None:cfg=load_profile(root)
    source=auxiliary_source(root,cfg)
    return {k:source[k] for k in active_asc_languages(cfg) if k!="sk"}

def web_readiness(root=ROOT):
    """Structural readiness only, not legal approval or translation quality."""
    cfg=load_profile(root)
    en=json.loads((root/"locales/en.json").read_text(encoding="utf-8"))
    privacy_source=root/"locales/privacy-en.json"
    privacy_en=json.loads(privacy_source.read_text(encoding="utf-8"))
    privacy_blob=privacy_source_blob(privacy_source)
    aux=auxiliary_source(root,cfg)
    pending={k for k,p in cfg["languageProfile"].items() if p["webStatus"]=="pending"}
    result={}
    for lang,p in cfg["languageProfile"].items():
        missing=[]
        if lang!="sk":
            local=root/f"locales/{lang}.json"
            privacy=root/f"locales/privacy-{lang}.json"
            if local.is_file():
                data=json.loads(local.read_text(encoding="utf-8"))
                for section in ("meta","strings"):
                    if set(data.get(section,{}))!=set(en[section]) or any(not isinstance(v,str) or not v.strip() for v in data.get(section,{}).values()):
                        missing.append("incomplete-"+section)
            else:missing.append("web-dictionary")
            if privacy.is_file():
                data=json.loads(privacy.read_text(encoding="utf-8"))
                if p["webStatus"]=="pending":
                    if not privacy_draft_valid(privacy_en,data,privacy_blob):
                        missing.append("privacy-draft-invalid-or-stale")
                elif not isinstance(data,dict) or "review" in data:
                    missing.append("privacy-review-not-accepted")
                elif set(data.get("cards",{}))!=set(privacy_en["cards"]) or set(data.get("hero",{}))!=set(privacy_en["hero"]):
                    missing.append("privacy-structure")
                else:
                    for card,value in privacy_en["cards"].items():
                        actual=data["cards"][card]
                        if not actual.get("title") or any(len(actual.get(k,[]))!=len(value.get(k,[])) for k in ("paragraphs","items")):
                            missing.append("privacy-card-coverage");break
            else:missing.append("privacy-dictionary")
            aux_record=aux.get(lang,{})
            if (not isinstance(aux_record,dict) or set(aux_record)!=set(aux["en"]) or
                    any(not isinstance(aux_record.get(k),dict) or
                        set(aux_record[k])!=set(aux["en"][k]) or
                        any(not isinstance(v,str) or not v.strip() for v in aux_record[k].values())
                        for k in ("invite","card"))):
                missing.append("auxiliary-pages")
        if lang in cfg["activationApprovals"]:
            # Accepted dictionaries are plain public JSON; the reviewed hashes stay
            # in the private registry. Never treat stripping review metadata as approval.
            approval=cfg["activationApprovals"][lang]
            try:
                identity=activation_identity(root,lang,cfg,aux)
                valid=(isinstance(approval,dict) and set(approval)==set(identity)|{"translationApproved","privacyApproved"}
                       and approval["translationApproved"] is True and approval["privacyApproved"] is True
                       and all(approval[k]==v for k,v in identity.items()))
                # Reuse the stricter pending structural/markup validator on the exact accepted content.
                accepted=json.loads((root/f"locales/privacy-{lang}.json").read_text(encoding="utf-8"))
                if not isinstance(accepted,dict) or "review" in accepted:
                    valid=False
                else:
                    valid=valid and privacy_draft_valid(privacy_en,{**accepted,"review":{
                        "status":"draft","sourceBlob":privacy_blob,"translationApproved":False,"privacyApproved":False}},privacy_blob)
            except (OSError,ValueError,TypeError,KeyError):
                valid=False
            if not valid:missing.append("activation-approval-invalid-or-stale")
        result[lang]={"webStatus":p["webStatus"],"missing":missing}
    return result

PROJECTION_SCRIPTS = ("i18n.js","link-i18n.js")
# One authoritative generated runtime, shared by portal and deep-link pages.
LANGUAGE_RUNTIME_SOURCE = "  // BEGIN GENERATED LANGUAGE RUNTIME\n  const tagKey = value => String(value ?? \"\").trim().toLowerCase().replace(/_/g,\"-\");\n  const languageAliases = new Map();\n  for(const [code,profile] of Object.entries(LANGUAGE_PROFILE)){\n    for(const alias of [code,profile.webTag,...profile.aliases]){\n      const key=tagKey(alias), prior=languageAliases.get(key);\n      if(prior && prior!==code)throw new Error(\"Ambiguous language projection\");\n      languageAliases.set(key,code);\n    }\n  }\n  const normalizeLanguage = value => {\n    let candidate=tagKey(value);\n    if(candidate.length>80||!/^[a-z]{2,3}(?:-[a-z0-9]{1,8}){0,6}$/.test(candidate))return null;\n    while(candidate){\n      if(languageAliases.has(candidate))return languageAliases.get(candidate);\n      const boundary=candidate.lastIndexOf(\"-\");\n      if(boundary<0)break;\n      candidate=candidate.slice(0,boundary);\n    }\n    return null;\n  };\n  const resolvePreference = (param,stored,browserLanguages) => {\n    const preferenceValue=value=>value===\"auto\"?\"auto\":normalizeLanguage(value);\n    const explicit=preferenceValue(param),saved=preferenceValue(stored);\n    const preference=explicit||saved||\"auto\";\n    const detected=Array.from(browserLanguages||[]).map(normalizeLanguage).find(Boolean)||\"en\";\n    return {explicit,preference,language:preference===\"auto\"?detected:preference};\n  };\n  const profileFor = code => Object.hasOwn(LANGUAGE_PROFILE,code)?LANGUAGE_PROFILE[code]:LANGUAGE_PROFILE.sk;\n  const applyLanguageMetadata = (root,code) => {\n    const profile=profileFor(code);\n    root.lang=profile.webTag;root.dir=profile.direction;\n  };\n  const localeFormat = (code,kind,value,options={}) => {\n    const locale=profileFor(code).formatLocale;\n    try{\n      if(kind===\"date\"){\n        const date=value instanceof Date?value:new Date(value);\n        return Number.isFinite(date.getTime())?new Intl.DateTimeFormat(locale,options).format(date):\"\";\n      }\n      if(kind===\"number\")return Number.isFinite(value)?new Intl.NumberFormat(locale,options).format(value):\"\";\n      if(kind===\"plural\")return Number.isFinite(value)?new Intl.PluralRules(locale,options).select(value):\"other\";\n    }catch(_){return kind===\"plural\"?\"other\":\"\";}\n    return \"\";\n  };\n  const pluralText = (code,count,forms,options={}) => {\n    const category=localeFormat(code,\"plural\",count,options);\n    const form=Object.hasOwn(forms||{},category)?forms[category]:forms?.other;\n    return typeof form===\"string\"?form.replaceAll(\"{count}\",localeFormat(code,\"number\",count)):\"\";\n  };\n  // END GENERATED LANGUAGE RUNTIME"
RUNTIME_PATTERN = re.compile(r"^  // BEGIN GENERATED LANGUAGE RUNTIME\n.*?^  // END GENERATED LANGUAGE RUNTIME$",re.M|re.S)
PROJECTION_PATTERN = re.compile(r"^  const LANGUAGE_PROFILE = (\{[^\n]*\});$",re.M)

def render_browser_projections(root=ROOT):
    """Generate both public runtime projections from the one canonical registry."""
    cfg=load_profile(root)
    expected=browser_projection(cfg)
    payload=json.dumps(expected,ensure_ascii=False,separators=(",",":"))
    rendered={}
    for script in PROJECTION_SCRIPTS:
        path=root/script
        source=path.read_text(encoding="utf-8")
        if len(list(PROJECTION_PATTERN.finditer(source)))!=1:
            raise ValueError("Missing or duplicate browser language projection: "+script)
        if len(list(RUNTIME_PATTERN.finditer(source)))!=1:
            raise ValueError("Missing or duplicate generated language runtime: "+script)
        projected=PROJECTION_PATTERN.sub(lambda _: "  const LANGUAGE_PROFILE = "+payload+";",source)
        projected=RUNTIME_PATTERN.sub(lambda _: LANGUAGE_RUNTIME_SOURCE,projected)
        if script=="link-i18n.js":
            if len(list(AUX_PATTERN.finditer(projected)))!=1:
                raise ValueError("Missing or duplicate generated auxiliary projection")
            auxiliary=json.dumps(auxiliary_projection(root,cfg),ensure_ascii=False,separators=(",",":"))
            projected=AUX_PATTERN.sub(lambda _: "  const data="+auxiliary+";",projected)
        rendered[script]=projected
    return rendered

def write_browser_projections(root=ROOT):
    """Explicit local generation only; no registry, approval or provider mutation."""
    readiness=web_readiness(root)
    if any(r["missing"] for r in readiness.values() if r["webStatus"]=="active"):
        raise ValueError("Active web language structurally incomplete")
    if any("privacy-draft-invalid-or-stale" in r["missing"] for r in readiness.values()):
        raise ValueError("Pending privacy draft invalid or stale")
    rendered=render_browser_projections(root)
    changed=[]
    for script,source in rendered.items():
        path=root/script
        if path.read_text(encoding="utf-8")!=source:
            path.write_text(source,encoding="utf-8")
            changed.append(script)
    validate(root)
    return changed

def validate(root=ROOT):
    cfg=load_profile(root)
    expected=browser_projection(cfg)
    for script in PROJECTION_SCRIPTS:
        match=PROJECTION_PATTERN.search((root/script).read_text(encoding="utf-8"))
        if not match or json.loads(match.group(1))!=expected:
            raise ValueError("Browser language projection drift: "+script)
        runtime=RUNTIME_PATTERN.findall((root/script).read_text(encoding="utf-8"))
        if runtime!=[LANGUAGE_RUNTIME_SOURCE]:
            raise ValueError("Generated language runtime drift: "+script)
    helper=(root/"link-i18n.js").read_text(encoding="utf-8")
    matches=AUX_PATTERN.findall(helper)
    if len(matches)!=1 or json.loads(matches[0])!=auxiliary_projection(root,cfg):
        raise ValueError("Auxiliary runtime projection drift")
    readiness=web_readiness(root)
    for lang,r in readiness.items():
        if r["webStatus"]=="active" and r["missing"]:
            raise ValueError("Active web language structurally incomplete: "+lang)
        if "privacy-draft-invalid-or-stale" in r["missing"]:
            raise ValueError("Pending privacy draft invalid or stale: "+lang)
    for lang in expected:
        if lang=="sk":continue
        d=json.loads((root/f"locales/{lang}.json").read_text(encoding="utf-8"))
        if any(not d["strings"].get(key) for key in POLICY_KEYS):
            raise ValueError("Missing policy translation")
    return readiness

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description="Validate or generate registry-derived web language projections")
    parser.add_argument("--write-projections",action="store_true",help="Explicit local regeneration of browser projections; does not activate languages")
    args=parser.parse_args()
    if args.write_projections:print(json.dumps({"changed":write_browser_projections()},ensure_ascii=False))
    cfg=load_profile()
    print(json.dumps({"languages":validate(),"appUILanguageEvidence":{a["slug"]:a["uiLanguageEvidence"]["status"] for a in cfg["apps"]},
                      "privacyApproved":False,"activationAuthorized":False},ensure_ascii=False,indent=2))
