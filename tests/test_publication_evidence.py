"""An archive may evolve only through exact, current source records."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts.publication_evidence import SourceReview, source_sha256


def encoded(value):
    return json.dumps(value, sort_keys=True).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class SourceEvidenceTests(unittest.TestCase):
    def setUp(self):
        parent = Path(__file__).resolve().parents[1] / "tmp"
        parent.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix="source-evidence-", dir=parent)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "source.py").write_bytes(b"current")
        self.old = {"result": "passed", "sources": [{"path": "source.py", "sha256": sha(b"old")}]}
        self.new = {"result": "passed", "sources": [{"path": "source.py", "sha256": sha(b"current")}]}
        (self.root / "old.json").write_bytes(encoded(self.old))
        (self.root / "new.json").write_bytes(encoded(self.new))
        self.review = {"schema": "deskbot.source_review/v1", "edition": "E3d-2",
            "current_report": "new.json", "reports": [{"path": "old.json", "sha256": sha(encoded(self.old)),
                "changes": [{"path": "source.py", "before_sha256": sha(b"old"),
                    "after_sha256": sha(b"current"), "reason": "catalog extension"}]}]}
        self.save()

    def save(self):
        (self.root / "review.json").write_bytes(encoded(self.review))

    def load(self):
        return SourceReview(self.root, "review.json")

    def test_reviewed_revision_and_report_reproduce(self):
        review = self.load()
        self.assertTrue(review.matches("old.json", "source.py", sha(b"old")))
        self.assertTrue(review.product_matches(encoded(self.old), encoded(self.new), "old.json"))
        self.assertEqual((self.root / "old.json").read_bytes(), encoded(self.old))

    def test_other_result_fields_and_unreviewed_digests_are_rejected(self):
        review = self.load()
        self.assertFalse(review.product_matches(encoded(self.old), encoded(self.new | {"result": "changed"}), "old.json"))
        self.assertFalse(review.matches("unreviewed.json", "source.py", sha(b"old")))
        self.assertFalse(review.matches("old.json", "source.py", sha(b"different")))

    def test_modified_archive_is_rejected(self):
        (self.root / "old.json").write_bytes(encoded(self.old | {"result": "modified"}))
        with self.assertRaisesRegex(ValueError, "archived report changed"):
            self.load()

    def test_modified_current_source_or_current_record_is_rejected(self):
        (self.root / "source.py").write_bytes(b"unreviewed change")
        with self.assertRaisesRegex(ValueError, "source revision evidence differs"):
            self.load()
        (self.root / "source.py").write_bytes(b"current")
        (self.root / "new.json").write_bytes(encoded(self.old))
        with self.assertRaisesRegex(ValueError, "source revision evidence differs"):
            self.load()

    def test_missing_original_digest_and_duplicate_records_are_rejected(self):
        self.review["reports"][0]["changes"][0]["before_sha256"] = sha(b"never recorded")
        self.save()
        with self.assertRaises(ValueError):
            self.load()
        self.review["reports"][0]["changes"][0]["before_sha256"] = sha(b"old")
        self.review["reports"] *= 2
        self.save()
        with self.assertRaisesRegex(ValueError, "duplicate archived report"):
            self.load()

    def test_evidence_paths_stay_inside_repository(self):
        self.review["current_report"] = "../outside.json"
        self.save()
        with self.assertRaisesRegex(ValueError, "outside repository"):
            self.load()

    def test_source_digest_follows_gitattributes_text_policy(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        (self.root / ".gitattributes").write_text(
            "*.py text eol=lf\n*.bin -text\n", encoding="ascii")
        text_raw = b"one\r\ntwo\r\n"
        binary_raw = b"one\r\ntwo\r\n\0"
        (self.root / "sample.py").write_bytes(text_raw)
        (self.root / "sample.bin").write_bytes(binary_raw)
        self.assertEqual(source_sha256(self.root, "sample.py"), sha(b"one\ntwo\n"))
        self.assertEqual(source_sha256(self.root, "sample.bin"), sha(binary_raw))

    def test_later_edition_has_its_own_exact_review_and_preserves_history(self):
        historical = (self.root / "review.json").read_bytes()
        intermediate = self.new
        (self.root / "intermediate.json").write_bytes(encoded(intermediate))
        (self.root / "source.py").write_bytes(b"later")
        latest = {"result": "passed", "sources": [{"path": "source.py", "sha256": sha(b"later")}]}
        (self.root / "latest.json").write_bytes(encoded(latest))
        review = {"schema": "deskbot.source_review/v1", "edition": "E3e",
            "current_report": "latest.json", "reports": []}
        for name, document in (("old.json", self.old), ("intermediate.json", intermediate)):
            review["reports"].append({"path": name, "sha256": sha(encoded(document)),
                "changes": [{"path": "source.py", "before_sha256": document["sources"][0]["sha256"],
                    "after_sha256": sha(b"later"), "reason": "reviewed later integration"}]})
        (self.root / "later-review.json").write_bytes(encoded(review))
        current = SourceReview(self.root, "later-review.json")
        self.assertTrue(current.product_matches(encoded(self.old), encoded(latest), "old.json"))
        self.assertTrue(current.matches("intermediate.json", "source.py", sha(b"current")))
        self.assertFalse(current.matches("unlisted.json", "source.py", sha(b"old")))
        self.assertEqual((self.root / "review.json").read_bytes(), historical)
        self.assertEqual((self.root / "old.json").read_bytes(), encoded(self.old))

    def test_historical_review_reproduces_recorded_endpoints(self):
        import importlib.util
        root = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location("historical_source_review_test",
            root / "scripts/build-e3d2-source-review.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        self.assertEqual(builder.products(), (root / builder.REVIEW).read_bytes())

    def test_e3e_review_reproduces_recorded_endpoints_after_later_source_changes(self):
        import importlib.util
        root = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location("historical_e3e_source_review_test",
            root / "scripts/build-e3e-source-review.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        self.assertEqual(builder.products(), (root / builder.REVIEW).read_bytes())
        builder.SourceReview(review=builder.REVIEW, verify_sources=False)

    def test_current_publication_review_reproduces_without_rewriting_history(self):
        import importlib.util
        root = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location("current_publication_review_test",
            root / "scripts/build-publication-20261227.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        for relative, expected in builder.products().items():
            self.assertEqual((root / relative).read_bytes(), expected)
        current = SourceReview(root, builder.REVIEW)
        self.assertEqual(current.current_report, builder.CURRENT)
        self.assertIn("artifacts/publication-20261129/source-snapshot.json", current.report_paths)
        historical_review = json.loads((root / "artifacts/publication-20261129/source-review.json").read_bytes())
        self.assertFalse(historical_review.get("historical_reports_rewritten", True))

    def test_reviewed_source_digest_map_reproduces_without_rewriting_archive(self):
        old = {"result": "passed", "source_sha256": {"source.py": sha(b"old")}}
        new = {"result": "passed", "source_sha256": {"source.py": sha(b"current")}}
        (self.root / "old-map.json").write_bytes(encoded(old))
        (self.root / "new-map.json").write_bytes(encoded(new))
        self.review["current_report"] = "new-map.json"
        self.review["reports"] = [{"path": "old-map.json", "sha256": sha(encoded(old)),
            "changes": [{"path": "source.py", "before_sha256": sha(b"old"),
                "after_sha256": sha(b"current"), "reason": "state query review"}]}]
        self.save()
        review = self.load()
        self.assertTrue(review.product_matches(encoded(old), encoded(new), "old-map.json"))
        self.assertEqual((self.root / "old-map.json").read_bytes(), encoded(old))

    def test_source_digest_map_rejects_shape_or_unreviewed_change(self):
        review = self.load()
        old = {"result": "passed", "source_sha256": {"source.py": sha(b"old")}}
        changed = {"result": "passed", "source_sha256": {"other.py": sha(b"current")}}
        self.assertFalse(review.product_matches(encoded(old), encoded(changed), "old.json"))
        changed = {"result": "passed", "source_sha256": {"source.py": sha(b"different")}}
        self.assertFalse(review.product_matches(encoded(old), encoded(changed), "old.json"))

    def test_local_evidence_redacts_device_paths_and_network_identifiers(self):
        import importlib.util
        root = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location("local_evidence_redaction_test",
            root / "scripts/publish-local-evidence.py")
        publisher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(publisher)
        local_path = "D:" + chr(92) + "502 Bad Gateway" + chr(92) + "Codex Project" + chr(92) + \
            "DeskBot" + chr(92) + "tmp" + chr(92) + "private.json"
        payload = {"device_id": "device-0123456789abcdef", "network": {
            "bssid": "a2:95:c2:1a:60:31", "ssid": "Galaxy S24+"},
            "path": local_path}
        raw, redactions = publisher.sanitize(encoded(payload), ".json")
        clean = json.loads(raw)
        self.assertEqual(clean["device_id"], "device-redacted")
        self.assertEqual(clean["network"]["bssid"], "<private-mac>")
        self.assertEqual(clean["network"]["ssid"], "<private-network>")
        self.assertEqual(clean["path"], "<local-path-redacted>")
        self.assertEqual(redactions["device_id"], 1)

    def test_local_evidence_redacts_network_addresses_from_logs(self):
        import importlib.util
        root = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location("local_evidence_log_redaction_test",
            root / "scripts/publish-local-evidence.py")
        publisher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(publisher)
        raw = ("Found AP: Galaxy S24+, BSSID: a2:95:c2:1a:60:31, RSSI: -27   \n"
               "wifi:connected with Galaxy S24+, aid = 7\t\rGot IP: 172.16.16.132\n").encode()
        clean, redactions = publisher.sanitize(raw, ".log")
        text = clean.decode()
        self.assertNotIn("Galaxy S24+", text)
        self.assertNotIn("a2:95:c2:1a:60:31", text)
        self.assertNotIn("172.16.16.132", text)
        self.assertIn("<private-network>", text)
        self.assertEqual(redactions["network_address"], 2)
        self.assertEqual(redactions["trailing_whitespace"], 2)

    def test_local_evidence_bundle_check_rejects_changed_or_outside_files(self):
        import importlib.util
        root = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location("local_evidence_bundle_check_test",
            root / "scripts/publish-local-evidence.py")
        publisher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(publisher)
        parent = root / "tmp"
        parent.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="evidence-bundle-", dir=parent) as folder:
            temporary = Path(folder)
            public_dir = "artifacts/agent-evidence/2026-12-27"
            payload_path = temporary / public_dir / "sample.json"
            payload_path.parent.mkdir(parents=True)
            payload_path.write_bytes(b'{"result":"passed"}\n')
            manifest_path = temporary / public_dir / "manifest.json"
            (temporary / public_dir / "README.md").write_text(publisher.readme_text(), encoding="utf-8")
            item = {"path": public_dir + "/sample.json", "published_sha256": sha(payload_path.read_bytes()),
                    "bytes": payload_path.stat().st_size}
            manifest_path.write_bytes(encoded({"schema": "deskbot.local_evidence_bundle/v1",
                "edition": "2026-12-27", "source_privacy": "device and local network identifiers redacted",
                "item_count": 1, "items": [item]}))
            with patch.object(publisher, "ROOT", temporary), patch.object(publisher, "PUBLIC_DIR", public_dir), \
                    patch.object(publisher, "MANIFEST", public_dir + "/manifest.json"):
                self.assertEqual(publisher.check_bundle(), (1, payload_path.stat().st_size))
                payload_path.write_bytes(b'{"result":"changed"}\n')
                with self.assertRaisesRegex(ValueError, "digest differs"):
                    publisher.check_bundle()
                item["path"] = "artifacts/elsewhere.json"
                manifest_path.write_bytes(encoded({"schema": "deskbot.local_evidence_bundle/v1",
                    "edition": "2026-12-27", "source_privacy": "device and local network identifiers redacted",
                    "item_count": 1, "items": [item]}))
                with self.assertRaisesRegex(ValueError, "out-of-range"):
                    publisher.check_bundle()


if __name__ == "__main__":
    unittest.main()
