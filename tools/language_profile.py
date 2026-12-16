#!/usr/bin/env python3
"""Language configuration and readiness; no network, writes, translation or activation."""
import json
import hashlib
import re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
FIELDS = {"name","ascLocale","storefront","appleLanguage","autoLabel","webStatus","mappingEvidence"}
PUBLIC_FIELDS = ("name","storefront","appleLanguage","autoLabel")
CODE = re.compile(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,2}")
POLICY_KEYS = ["Oznámenia o nových verziách v kanáli Telegram sú publikované v slovenčine.","Otázky môžete posielať v ľubovoľnom jazyku. Budeme sa snažiť odpovedať vo vašom jazyku.","Správy v diskusnej skupine môžu vidieť aj ostatní členovia. Nezverejňujte osobné ani citlivé údaje.","Ďalšie jazyky podpory","Obsah je dostupný iba v slovenčine.","Screenshoty z App Store","Screenshoty z App Store – slovenská lokalizácia","Ukážkové obrázky webu obsahujú ukážkové údaje; jazyk nemusí zodpovedať zvolenému jazyku."]

def load_profile(root=ROOT):
    cfg=json.loads((root/"assets/appstore/config.json").read_text(encoding="utf-8"))
    profiles=cfg.get("languageProfile")
    if not isinstance(profiles,dict) or not profiles or len(profiles)>80:
        raise ValueError("Invalid language profile")
    seen=set()
    for lang,p in profiles.items():
        if not re.fullmatch(r"[a-z]{2,3}",lang) or not isinstance(p,dict) or set(p)!=FIELDS:
            raise ValueError("Invalid language profile entry")
        if any(not isinstance(p[k],str) or not p[k].strip() or len(p[k])>100 for k in FIELDS-{"storefront"}):
            raise ValueError("Invalid profile text")
        if not CODE.fullmatch(p["ascLocale"]) or p["ascLocale"] in seen or p["appleLanguage"]!=lang:
            raise ValueError("Ambiguous exact locale mapping")
        seen.add(p["ascLocale"])
        if p["webStatus"]=="active":
            if not isinstance(p["storefront"],str) or not re.fullmatch(r"[a-z]{2}",p["storefront"]):
                raise ValueError("Active web language requires explicit storefront")
        elif p["webStatus"]!="pending" or p["storefront"] is not None:
            raise ValueError("Pending web language cannot configure public lookup")
    active={k:v for k,v in profiles.items() if v["webStatus"]=="active"}
    if "sk" not in active or active["sk"]["ascLocale"]!="sk" or active["sk"]["storefront"]!="sk":
        raise ValueError("Slovak release source must remain explicit")
    if cfg["storefronts"]!={k:v["storefront"] for k,v in active.items()}:
        raise ValueError("Storefront projection differs from language profile")
    fallback=cfg.get("privacyFallbacks",{})
    if not isinstance(fallback,dict) or not set(fallback)<=set(active) or any(k in ("sk","en") or v!="en" for k,v in fallback.items()):
        raise ValueError("Invalid privacy fallback configuration")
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

def web_readiness(root=ROOT):
    """Structural readiness only, not legal approval or translation quality."""
    cfg=load_profile(root)
    en=json.loads((root/"locales/en.json").read_text(encoding="utf-8"))
    privacy_en=json.loads((root/"locales/privacy-en.json").read_text(encoding="utf-8"))
    pending_reference=root/"tools/language-review/privacy-en.json"
    pending_raw=pending_reference.read_bytes() if pending_reference.is_file() else None
    pending_en=json.loads(pending_raw) if pending_raw is not None else privacy_en
    pending_blob=(hashlib.sha1(b"blob "+str(len(pending_raw)).encode("ascii")+b"\0"+pending_raw).hexdigest() if pending_raw is not None else None)
    match=re.search(r"const data=(\{[^\n]*\});",(root/"link-i18n.js").read_text(encoding="utf-8"))
    if not match:raise ValueError("Auxiliary localization inventory unavailable")
    aux=json.loads(match.group(1))
    # Draft auxiliary copy is deliberately excluded from the runtime script
    # and public staging allowlist until approved activation.
    pending_file=root/"locales/auxiliary-pending.json"
    pending_aux=json.loads(pending_file.read_text(encoding="utf-8")) if pending_file.is_file() else {}
    pending={k for k,p in cfg["languageProfile"].items() if p["webStatus"]=="pending"}
    if not isinstance(pending_aux,dict) or not set(pending_aux)<=pending or set(aux)&set(pending_aux):
        raise ValueError("Invalid pending auxiliary inventory or premature runtime activation")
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
            if lang in cfg.get("privacyFallbacks",{}):
                # English public text is the approved operational fallback; a local
                # draft must never be readable via the public locale filename.
                if privacy.exists() or not (root/"locales/privacy-en.json").is_file() or "review" in privacy_en:
                    missing.append("unsafe-privacy-fallback")
            elif privacy.is_file():
                data=json.loads(privacy.read_text(encoding="utf-8"))
                reference=pending_en if lang in pending else privacy_en
                if lang in pending and pending_blob is not None:
                    review=data.get("review",{})
                    if (review.get("sourceBlob")!=pending_blob or review.get("status")!="draft" or
                            review.get("translationApproved") is not False or review.get("privacyApproved") is not False):
                        missing.append("privacy-draft-provenance")
                if set(data.get("cards",{}))!=set(reference["cards"]) or set(data.get("hero",{}))!=set(reference["hero"]):
                    missing.append("privacy-structure")
                else:
                    for card,value in reference["cards"].items():
                        actual=data["cards"][card]
                        if not actual.get("title") or any(len(actual.get(k,[]))!=len(value.get(k,[])) for k in ("paragraphs","items")):
                            missing.append("privacy-card-coverage");break
            else:missing.append("privacy-dictionary")
            aux_record=(pending_aux if p["webStatus"]=="pending" else aux).get(lang,{})
            if (not isinstance(aux_record,dict) or set(aux_record)!=set(aux["en"]) or
                    any(not isinstance(aux_record.get(k),dict) or
                        set(aux_record[k])!=set(aux["en"][k]) or
                        any(not isinstance(v,str) or not v.strip() for v in aux_record[k].values())
                        for k in ("invite","card"))):
                missing.append("auxiliary-pages")
        result[lang]={"webStatus":p["webStatus"],"missing":missing}
    return result

def validate(root=ROOT):
    cfg=load_profile(root)
    expected=browser_projection(cfg)
    match=re.search(r"^  const LANGUAGE_PROFILE = (\{[^\n]*\});$",(root/"i18n.js").read_text(encoding="utf-8"),re.M)
    if not match or json.loads(match.group(1))!=expected:
        raise ValueError("Browser language projection drift")
    fallback=re.search(r"^  const PRIVACY_FALLBACK = (\{[^\n]*\});$",(root/"i18n.js").read_text(encoding="utf-8"),re.M)
    if not fallback or set(json.loads(fallback.group(1)))!=set(cfg.get("privacyFallbacks",{})) or any(not v for v in json.loads(fallback.group(1)).values()):
        raise ValueError("Privacy notice projection drift")
    readiness=web_readiness(root)
    for lang,r in readiness.items():
        if r["webStatus"]=="active" and r["missing"]:
            raise ValueError("Active web language structurally incomplete: "+lang)
    for lang in expected:
        if lang=="sk":continue
        d=json.loads((root/f"locales/{lang}.json").read_text(encoding="utf-8"))
        if any(not d["strings"].get(key) for key in POLICY_KEYS):
            raise ValueError("Missing policy translation")
    return readiness

if __name__=="__main__":
    cfg=load_profile()
    print(json.dumps({"languages":validate(),"appUILanguageEvidence":{a["slug"]:a["uiLanguageEvidence"]["status"] for a in cfg["apps"]},
                      "privacyApproved":False,"activationAuthorized":True},ensure_ascii=False,indent=2))
