import json
import tempfile
import unittest
from pathlib import Path

from scripts.validate_community_submissions import ValidationError, load_json, validate_directory, validate_record


def valid_record():
    return {
        "record_id": "sample-person",
        "person_name": "Sample Person",
        "story_basis": "personal_memory",
        "short_bio": "A short biography with enough detail.",
        "story": "A personal memory and life story with enough detail to pass validation.",
        "life_dates": {"birth": "", "death": ""},
        "location": "",
        "sources": [],
        "image": None,
        "consent_confirmed": True,
        "rights_confirmed": True,
        "review_status": "pending",
    }


class CommunitySubmissionTests(unittest.TestCase):
    def test_valid_record_passes(self):
        validate_record(Path("sample-person.json"), valid_record())

    def test_missing_consent_fails(self):
        record = valid_record()
        record["consent_confirmed"] = False
        with self.assertRaises(ValidationError):
            validate_record(Path("sample-person.json"), record)

    def test_unreviewed_status_is_required(self):
        record = valid_record()
        record["review_status"] = "approved"
        with self.assertRaises(ValidationError):
            validate_record(Path("sample-person.json"), record)

    def test_private_fields_are_rejected(self):
        record = valid_record()
        record["phone"] = "123456"
        with self.assertRaises(ValidationError):
            validate_record(Path("sample-person.json"), record)

    def test_image_requires_rights_basis(self):
        record = valid_record()
        record["image"] = {"url": "https://example.org/photo.jpg", "rights_basis": "unclear"}
        with self.assertRaises(ValidationError):
            validate_record(Path("sample-person.json"), record)

    def test_documented_story_requires_source(self):
        record = valid_record()
        record["story_basis"] = "documented_sources"
        with self.assertRaises(ValidationError):
            validate_record(Path("sample-person.json"), record)

    def test_file_name_must_match_identifier(self):
        with self.assertRaises(ValidationError):
            validate_record(Path("different-name.json"), valid_record())

    def test_duplicate_json_keys_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "record.json"
            path.write_text('{"record_id":"one","record_id":"two"}', encoding="utf-8")
            with self.assertRaises(ValidationError):
                load_json(path)

    def test_nested_private_fields_are_rejected(self):
        record = valid_record()
        record["sources"] = [{"title": "Source", "url": "https://example.org", "email": "private"}]
        with self.assertRaises(ValidationError):
            validate_record(Path("sample-person.json"), record)

    def test_nested_unknown_fields_are_rejected(self):
        record = valid_record()
        record["life_dates"]["extra"] = "value"
        with self.assertRaises(ValidationError):
            validate_record(Path("sample-person.json"), record)

    def test_valid_directory_passes(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / "sample-person.json").write_text(json.dumps(valid_record()), encoding="utf-8")
            self.assertEqual(validate_directory(directory), 1)


if __name__ == "__main__":
    unittest.main()
