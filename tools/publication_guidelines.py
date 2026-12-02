"""Shared editorial checks: published texts are never truncated or blocked for length."""
import json
import re
from pathlib import Path

RULES_PATH = Path(__file__).resolve().parents[1] / "publication-guidelines.json"
def load_rules():
    rules = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    if rules.get("schemaVersion") != 1 or rules.get("policyVersion") != "1.1":
        raise ValueError("Unsupported publication guidelines")
    for field in ("name","subtitle","shortDescription","promotionalText","description","notes","keywords"):
        spec = rules["fields"][field]
        if type(spec["max"]) is not int or spec["max"] <= 0 or spec["unit"] not in ("characters","utf8-bytes"):
            raise ValueError("Invalid publication limit")
        if "recommendedMax" in spec and not 0 <= spec["recommendedMin"] <= spec["recommendedMax"] <= spec["max"]:
            raise ValueError("Invalid recommended range")
    if not rules["behavior"]["neverTruncate"]:
        raise ValueError("Unexpected publication policy")
    return rules

RULES = load_rules()
LIMITS = {key: spec["max"] for key,spec in RULES["fields"].items()}

def measure(value, unit):
    return len(value.encode("utf-8")) if unit == "utf8-bytes" else len(value)

def warnings_for(fields):
    result = []
    for key, spec in RULES["fields"].items():
        value = fields.get(key)
        if isinstance(value, str) and measure(value,spec["unit"]) > spec["max"]:
            result.append(f'{key}: exceeds {spec["max"]} {spec["unit"]}')
    notes = fields.get("notes")
    if isinstance(notes, str):
        rule = RULES["notes"]
        lines = [line.strip() for line in notes.splitlines() if line.strip()]
        if len(lines) > rule["maxBullets"]:
            result.append(f'notes: exceeds {rule["maxBullets"]} lines')
        if any(len(line.lstrip("•- ")) > rule["maxLineLength"] for line in lines):
            result.append(f'notes: line exceeds {rule["maxLineLength"]} characters')
        if re.search(r"\n[ \t]*\n[ \t]*\n",notes.replace("\r\n","\n")):
            result.append("notes: excessive blank lines")
    desc = fields.get("description")
    if isinstance(desc, str):
        bullets = sum(bool(re.match(r"^\s*[•-]\s+",line)) for line in desc.splitlines())
        if bullets > RULES["description"]["maxBullets"]:
            result.append(f'description: exceeds {RULES["description"]["maxBullets"]} bullets')
    return result

def report_for(fields):
    """Machine-readable, per-field lengths for future Developer/Release Preflight."""
    lengths = {}
    for key,spec in RULES["fields"].items():
        value = fields.get(key)
        if isinstance(value,str):
            count = measure(value,spec["unit"])
            lengths[key] = {"count":count,"unit":spec["unit"],"max":spec["max"],
                "status":"over-limit" if count>spec["max"] else
                "above-recommended" if count>spec.get("recommendedMax",spec["max"]) else "within-limit"}
    recommendations = []
    notes = fields.get("notes")
    if isinstance(notes, str):
        lines = [line for line in notes.splitlines() if line.strip()]
        bullets = sum(bool(re.match(r"^\s*[•-]\s+",line)) for line in lines)
        rule = RULES["notes"]
        if not rule["recommendedBulletMin"] <= bullets <= rule["recommendedBulletMax"]:
            recommendations.append("notes: prefer 4–7 bullets")
    return {"schemaVersion":1,"policyVersion":RULES["policyVersion"],
            "fields":lengths,"warnings":warnings_for(fields),"recommendations":recommendations}
