"""Bounded failure diagnostics. Never emit raw provider values, identifiers or exceptions."""
from contextlib import contextmanager
from urllib.error import HTTPError

APPS = frozenset(("strazca-terminov","lexdrive","jurajcalc","penazenka-kariet"))
from language_profile import load_profile

def known_language(lang):
    # Only codes from the canonical registry, never arbitrary provider strings.
    try:
        return isinstance(lang,str) and lang in load_profile()["languageProfile"]
    except (OSError,ValueError,TypeError,KeyError):
        return False
STAGES = frozenset(("authorization","credential-config","credential-file","signer","catalog-read",
    "catalog-inventory","app-identity","public-release","version-list","version-selection",
    "localization-list","locale-inventory","locale-text","app-info","slovak-required","media-stage",
    "media-inventory","media-icon","media-gallery","media-budget","media-persist","local-persist",
    "acceptance-evidence","evidence-app","evidence-app-info","evidence-text","evidence-media","unknown"))
# Only exact, locally authored messages may become public diagnostic codes.
# Arbitrary exception text, URLs, response bodies, ids, key values never get logged.
REASONS = {
    "ASC automation not authorized":"AUTOMATION_DISABLED",
    "ASC credentials not configured":"CREDENTIALS_MISSING",
    "Invalid private key format":"PEM_FORMAT",
    "Invalid key identifiers":"KEY_ID_FORMAT",
    "Private key must be owner-only (0600)":"KEY_FILE_MODE",
    "Private key must be outside repository in 0700 directory":"KEY_DIRECTORY_MODE",
    "Invalid ECDSA signature":"SIGNATURE_FORMAT",
    "Invalid ECDSA integer":"SIGNATURE_FORMAT",
    "Invalid ECDSA length":"SIGNATURE_FORMAT",
    "Invalid ECDSA encoding":"SIGNATURE_FORMAT",
    "Invalid ECDSA value":"SIGNATURE_FORMAT",
    "Invalid ECDSA trailing data":"SIGNATURE_FORMAT",
    "Unexpected catalog inventory":"CATALOG_INVENTORY",
    "App ID mismatch":"APP_ID_MISMATCH",
    "Missing Slovak public release":"PUBLIC_SK_MISSING",
    "Public release and catalog differ; refresh first":"PUBLIC_RELEASE_MISMATCH",
    "Public release mismatch":"PUBLIC_RELEASE_MISMATCH",
    "No unique published iOS version":"PUBLISHED_VERSION_UNVERIFIED",
    "Invalid version resource":"VERSION_RESOURCE_INVALID",
    "Pagination requires review":"PAGINATION_HOLD",
    "Invalid Apple response":"RESPONSE_SHAPE",
    "Unexpected localization resource":"LOCALE_RESOURCE",
    "Invalid or duplicate ASC locale inventory":"LOCALE_INVENTORY_INVALID",
    "Duplicate locale":"LOCALE_DUPLICATE",
    "Unexpected metadata size":"METADATA_SIZE",
    "Missing current Slovak release metadata":"EXACT_SK_MISSING",
    "Missing isolated media staging directory":"STAGING_MISSING",
    "Unsafe media staging directory":"STAGING_UNSAFE",
    "Run byte budget exceeded":"MEDIA_BUDGET",
    "Duplicate gallery image":"MEDIA_DUPLICATE",
    "Placement not approved":"PLACEMENT_NOT_APPROVED",
    "Screenshot incomplete":"SCREENSHOT_INCOMPLETE",
    "Unexpected image template":"MEDIA_TEMPLATE",
    "Unknown image template":"MEDIA_TEMPLATE",
    "Acceptance evidence incomplete or inconsistent":"EVIDENCE_MISMATCH",
    "Invalid app info resource":"APP_INFO_RESOURCE_INVALID",
    "No unique published app info":"PUBLISHED_APP_INFO_UNVERIFIED",
    "Unexpected app info localization resource":"APP_INFO_LOCALE_RESOURCE",
    "Invalid or duplicate app info locale":"APP_INFO_LOCALE_INVALID",
}
def failure_code(exc):
    if isinstance(exc,HTTPError):
        return "HTTP_"+str(exc.code) if type(exc.code) is int and 400<=exc.code<=599 else "HTTP_OTHER"
    if isinstance(exc,ValueError) and len(exc.args)==1 and type(exc.args[0]) is str:
        return REASONS.get(exc.args[0],"VALIDATION_FAILED")
    if isinstance(exc,TimeoutError):return "TIMEOUT"
    if isinstance(exc,OSError):return "IO_FAILED"
    if isinstance(exc,(TypeError,KeyError,AttributeError)):return "DATA_SHAPE"
    return "UNCLASSIFIED"

class ASCFailure(ValueError):
    def __init__(self,stage,app,lang,exc):
        self.stage=stage if stage in STAGES else "unknown"
        self.app=app if isinstance(app,str) and app in APPS else None
        self.lang=lang if known_language(lang) else None
        self.code=failure_code(exc)
        super().__init__("ASC diagnostic HOLD")
    def record(self):
        return {"stage":self.stage,"app":self.app,"language":self.lang,"code":self.code}

@contextmanager
def diagnostic_stage(stage,app=None,lang=None):
    try:
        yield
    except ASCFailure:
        raise
    except Exception as exc:
        raise ASCFailure(stage,app,lang,exc) from None

def diagnostic_record(exc,stage="unknown",app=None,lang=None):
    return (exc if isinstance(exc,ASCFailure) else ASCFailure(stage,app,lang,exc)).record()
