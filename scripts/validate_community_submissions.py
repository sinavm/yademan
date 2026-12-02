import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIRECTORY = ROOT / "data" / "community" / "submissions"
SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DISALLOWED_KEYS = {
    "national_id",
    "identity_number",
    "phone",
    "email",
    "private_email",
    "private_phone",
    "exact_address",
    "home_address",
    "passport_number",
}


class ValidationError(ValueError):
    pass


def reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValidationError("duplicate JSON key: " + key)
        result[key] = value
    return result


def require_text(record, key, minimum, maximum):
    value = record.get(key)
    if not isinstance(value, str):
        raise ValidationError(key + " must be text")
    value = value.strip()
    if len(value) < minimum or len(value) > maximum:
        raise ValidationError(key + " has an invalid length")
    return value


def validate_url(value, field):
    if not isinstance(value, str):
        raise ValidationError(field + " must be text")
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValidationError(field + " must be an HTTPS URL")


def reject_private_fields(value):
    if isinstance(value, dict):
        if DISALLOWED_KEYS.intersection(value):
            raise ValidationError("private fields are not allowed")
        for nested in value.values():
            reject_private_fields(nested)
    elif isinstance(value, list):
        for nested in value:
            reject_private_fields(nested)


def reject_unknown_fields(value, allowed, field):
    unknown = set(value).difference(allowed)
    if unknown:
        raise ValidationError(field + " contains unknown fields")


def validate_record(path, record):
    if not isinstance(record, dict):
        raise ValidationError("record must be a JSON object")

    reject_private_fields(record)

    required = {
        "record_id",
        "person_name",
        "story_basis",
        "short_bio",
        "story",
        "sources",
        "image",
        "consent_confirmed",
        "rights_confirmed",
        "review_status",
    }
    missing = required.difference(record)
    if missing:
        raise ValidationError("missing required fields: " + ", ".join(sorted(missing)))

    record_id = require_text(record, "record_id", 3, 80)
    if not SLUG_PATTERN.fullmatch(record_id):
        raise ValidationError("record_id must be a lowercase slug")
    if path.stem != record_id:
        raise ValidationError("file name must match record_id")

    require_text(record, "person_name", 2, 160)
    require_text(record, "short_bio", 10, 600)
    require_text(record, "story", 30, 12000)

    if record.get("story_basis") not in {"personal_memory", "documented_sources", "mixed"}:
        raise ValidationError("story_basis is not supported")

    if record.get("review_status") != "pending":
        raise ValidationError("new submissions must use pending review status")

    if record.get("consent_confirmed") is not True:
        raise ValidationError("consent_confirmed must be true")

    if record.get("rights_confirmed") is not True:
        raise ValidationError("rights_confirmed must be true")

    sources = record.get("sources")
    if not isinstance(sources, list):
        raise ValidationError("sources must be a list")
    if record["story_basis"] in {"documented_sources", "mixed"} and not sources:
        raise ValidationError("documented stories require at least one source")

    for source in sources:
        if not isinstance(source, dict):
            raise ValidationError("each source must be an object")
        reject_unknown_fields(source, {"title", "url"}, "source")
        if not isinstance(source.get("title"), str) or not source["title"].strip():
            raise ValidationError("each source requires a title")
        validate_url(source.get("url"), "source URL")

    image = record.get("image")
    if image is not None:
        if not isinstance(image, dict):
            raise ValidationError("image must be null or an object")
        reject_unknown_fields(image, {"url", "rights_basis", "attribution"}, "image")
        validate_url(image.get("url"), "image URL")
        if not isinstance(image.get("rights_basis"), str) or len(image["rights_basis"].strip()) < 12:
            raise ValidationError("image requires a clear rights basis")
        if not isinstance(image.get("attribution", ""), str):
            raise ValidationError("image attribution must be text")

    dates = record.get("life_dates", {})
    if not isinstance(dates, dict):
        raise ValidationError("life_dates must be an object")
    reject_unknown_fields(dates, {"birth", "death"}, "life_dates")
    for key in ("birth", "death"):
        value = dates.get(key, "")
        if not isinstance(value, str) or len(value) > 40:
            raise ValidationError("life date has an invalid value")

    location = record.get("location", "")
    if not isinstance(location, str) or len(location) > 120:
        raise ValidationError("location has an invalid value")

    allowed = required | {"life_dates", "location"}
    unknown = set(record).difference(allowed)
    if unknown:
        raise ValidationError("unknown fields: " + ", ".join(sorted(unknown)))


def load_json(path):
    try:
        return json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=reject_duplicate_keys,
        )
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValidationError("cannot read valid JSON: " + str(error)) from error


def validate_directory(directory):
    if not directory.exists():
        return 0
    files = sorted(directory.glob("*.json"))
    seen = set()
    for path in files:
        record = load_json(path)
        validate_record(path, record)
        record_id = record["record_id"]
        if record_id in seen:
            raise ValidationError("duplicate record_id: " + record_id)
        seen.add(record_id)
    return len(files)


def main():
    directory = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_DIRECTORY
    try:
        count = validate_directory(directory)
    except ValidationError as error:
        print("Community submission validation failed: " + str(error))
        return 1
    print("Community submission validation passed")
    print("Pending records checked: " + str(count))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
