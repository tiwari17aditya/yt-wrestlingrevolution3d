"""Tests validating the single-folder Gmail import XML and email coverage."""

import xml.etree.ElementTree as ET
from pathlib import Path

from scripts.setup_gmail_rules import PARENT_LABEL, TARGET_LABELS, generate_gmail_filters_xml

ATOM_NS = {"atom": "http://www.w3.org/2005/Atom", "apps": "http://schemas.google.com/apps/2006"}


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
