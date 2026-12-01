"""Editorial warnings only; never truncate, rewrite or block delivery for length."""
LIMITS = {"name": 30, "subtitle": 30, "shortDescription": 100,
          "promotionalText": 170, "description": 800, "notes": 400}
def warnings_for(fields):
    result = []
    for key, limit in LIMITS.items():
        value = fields.get(key)
        if isinstance(value, str) and len(value) > limit:
            result.append(f"{key}: exceeds {limit} characters")
    notes = fields.get("notes")
    if isinstance(notes, str):
        lines = [line.strip() for line in notes.splitlines() if line.strip()]
        if len(lines) > 8:
            result.append("notes: exceeds 8 lines")
        if any(len(line.lstrip("•- ")) > 65 for line in lines):
            result.append("notes: line exceeds 65 characters")
    return result
