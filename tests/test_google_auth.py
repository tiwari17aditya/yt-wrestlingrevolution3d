"""Tests for GoogleAuth invalid_grant handling, service account JSON fallback, and drive-cron IngestionError alerting."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.exceptions import IngestionError
from src.google_auth import get_google_credentials


def test_invalid_grant_returns_none_and_supports_service_account_json(monkeypatch, tmp_path):
    monkeypatch.setenv("GCP_CLIENT_ID", "cid")
    monkeypatch.setenv("GCP_CLIENT_SECRET", "csec")
    monkeypatch.setenv("GCP_REFRESH_TOKEN", "expired_tok")
    monkeypatch.delenv("GCP_SERVICE_ACCOUNT_JSON", raising=False)

    fake_creds = MagicMock()
    fake_creds.refresh.side_effect = Exception("('invalid_grant: Token has been expired or revoked.',)")

    with patch("src.google_auth.Credentials", return_value=fake_creds):
        res = get_google_credentials(
            token_file=tmp_path / "missing_token.json",
            service_account_file=tmp_path / "missing_sa.json",
        )
    assert res is None

    # Service account JSON fallback works if provided in secrets
    sa_payload = {"type": "service_account", "project_id": "demo"}
    monkeypatch.setenv("GCP_SERVICE_ACCOUNT_JSON", json.dumps(sa_payload))
    fake_sa_creds = MagicMock()
    with patch("src.google_auth.Credentials", return_value=fake_creds), patch(
        "src.google_auth.service_account.Credentials.from_service_account_info",
        return_value=fake_sa_creds,
    ) as mock_sa:
        res_sa = get_google_credentials(token_file=tmp_path / "missing_token.json")
    assert res_sa is fake_sa_creds
    mock_sa.assert_called_once()


def test_drive_cron_sends_smtp_alert_on_ingestion_auth_error(tmp_path):
    from src.main import run_drive_cron

    err = IngestionError(
        operation="connect",
        root_cause="Missing Google Drive credentials.",
        recovery_action="Re-run scripts/setup_google_auth.py",
    )

    with patch("src.main.GoogleDriveClient") as mock_drive_cls, patch(
        "src.notifications.email_client.EmailNotifier"
    ) as mock_email_cls, patch("src.main.ProcessingLock") as mock_lock_cls:
        mock_lock_cls.return_value.acquire.return_value = True
        mock_drive_cls.return_value.connect.side_effect = err

        exit_code = run_drive_cron(dry_run=True, limit=1)

    assert exit_code == 1
    mock_email_cls.return_value.send_failure_notification.assert_called_once()
