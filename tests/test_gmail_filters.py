"""Tests validating single-folder Gmail import XML and automated old-rule deletion."""

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List

from scripts.setup_gmail_rules import (
    PARENT_LABEL,
    TARGET_LABELS,
    cleanup_and_install_gmail_api,
    generate_gmail_filters_xml,
    is_legacy_project_label,
    is_project_filter,
)

ATOM_NS = {"atom": "http://www.w3.org/2005/Atom", "apps": "http://schemas.google.com/apps/2006"}


class _Exec:
    def __init__(self, payload: Any):
        self._payload = payload

    def execute(self) -> Any:
        return self._payload


class _FakeGmailService:
    """Minimal in-memory mock of Gmail API v1 labels/filters/messages."""

    def __init__(self) -> None:
        self.labels: List[Dict[str, str]] = [
            {"id": "Label_1", "name": "Wrestling Revolution"},
            {"id": "Label_2", "name": "Wrestling Revolution/Success"},
            {"id": "Label_3", "name": "Wrestling Revolution/Alerts"},
            {"id": "Label_4", "name": "Personal"},
        ]
        self.filters: List[Dict[str, Any]] = [
            {"id": "old_wr_1", "criteria": {"query": '"Wrestling Revolution Pipeline"'}, "action": {"addLabelIds": ["Label_2"]}},
            {"id": "old_wr_2", "criteria": {"from": "notifications@github.com", "query": "yt-wrestlingrevolution3d"}, "action": {"addLabelIds": ["Label_1"]}},
            {"id": "keep_personal", "criteria": {"from": "bank@example.com"}, "action": {"addLabelIds": ["Label_4"]}},
        ]
        self.deleted_filters: List[str] = []
        self.deleted_labels: List[str] = []
        self.modified_batches: List[Dict[str, Any]] = []

    def users(self):
        svc = self

        class _Labels:
            def list(self, userId="me"):
                return _Exec({"labels": list(svc.labels)})

            def create(self, userId="me", body=None):
                new_lbl = {"id": f"Label_{len(svc.labels)+1}", "name": body["name"]}
                svc.labels.append(new_lbl)
                return _Exec(new_lbl)

            def delete(self, userId="me", id=""):
                svc.deleted_labels.append(id)
                svc.labels = [l for l in svc.labels if l["id"] != id]
                return _Exec({})

        class _Filters:
            def list(self, userId="me"):
                return _Exec({"filter": list(svc.filters)})

            def delete(self, userId="me", id=""):
                svc.deleted_filters.append(id)
                svc.filters = [f for f in svc.filters if f["id"] != id]
                return _Exec({})

            def create(self, userId="me", body=None):
                nf = {"id": f"new_{len(svc.filters)+1}", **body}
                svc.filters.append(nf)
                return _Exec(nf)

        class _Settings:
            def filters(self):
                return _Filters()

        class _Messages:
            def list(self, userId="me", q="", pageToken=None, maxResults=500):
                return _Exec({"messages": [{"id": "m1"}, {"id": "m2"}]})

            def batchModify(self, userId="me", body=None):
                svc.modified_batches.append(body)
                return _Exec({})

        class _Users:
            def labels(self):
                return _Labels()

            def settings(self):
                return _Settings()

            def messages(self):
                return _Messages()

        return _Users()


def test_gmail_filters_xml_valid_single_folder_and_skip_inbox():
    xml_path = Path("config/gmail_filters.xml")
    assert xml_path.exists()

    tree = ET.parse(xml_path)
    root = tree.getroot()
    entries = root.findall("atom:entry", ATOM_NS)
    assert len(entries) >= 2

    combined_queries = []
    for entry in entries:
        props = {
            p.attrib["name"]: p.attrib["value"]
            for p in entry.findall("apps:property", ATOM_NS)
        }
        assert props["label"] == PARENT_LABEL
        assert props["shouldArchive"] == "true"
        assert props["shouldNeverSpam"] == "true"
        assert props["shouldNeverMarkAsImportant"] == "true"
        combined_queries.append(props.get("hasTheWord", ""))

    joined = " ".join(combined_queries)
    for required_term in [
        "Wrestling Revolution",
        "Wrestling-Revolution",
        "| WR #",
        "yt-wrestlingrevolution3d",
        "tiwari17aditya/yt-wrestlingrevolution3d",
    ]:
        assert required_term in joined

    assert TARGET_LABELS == ["Wrestling Revolution"]


def test_generate_gmail_filters_xml_roundtrip(tmp_path):
    out_file = tmp_path / "gmail_filters.xml"
    result = generate_gmail_filters_xml(out_file)
    assert result == out_file
    assert out_file.exists()

    raw_text = out_file.read_text(encoding="utf-8")
    assert "&quot;" in raw_text

    parsed = ET.parse(out_file)
    assert len(parsed.getroot().findall("atom:entry", ATOM_NS)) == 2


def test_cleanup_and_install_deletes_old_project_rules_and_keeps_unrelated():
    fake = _FakeGmailService()
    stats = cleanup_and_install_gmail_api(fake)

    assert stats["deleted_filters"] == 2
    assert set(fake.deleted_filters) == {"old_wr_1", "old_wr_2"}
    # Personal filter MUST stay intact
    remaining_ids = {f["id"] for f in fake.filters}
    assert "keep_personal" in remaining_ids
    assert stats["created_filters"] == 2

    # Legacy sub-labels deleted, single 'Wrestling Revolution' + 'Personal' kept
    assert set(fake.deleted_labels) == {"Label_2", "Label_3"}
    assert {l["name"] for l in fake.labels} == {"Wrestling Revolution", "Personal"}

    # Messages migrated into single folder and removed from Inbox & legacy sub-labels
    assert stats["migrated_messages"] == 2
    batch = fake.modified_batches[0]
    assert batch["addLabelIds"] == ["Label_1"]
    assert "INBOX" in batch["removeLabelIds"]
    assert "Label_2" in batch["removeLabelIds"]
    assert is_legacy_project_label("Wrestling Revolution/Success") is True
    assert is_legacy_project_label("Personal") is False
    assert is_project_filter({"criteria": {"query": "yt-wrestlingrevolution3d"}}) is True
