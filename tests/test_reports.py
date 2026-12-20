"""Unit tests for WeeklyReportGenerator & MonthlyReportGenerator."""

from pathlib import Path
from unittest.mock import patch

from src.notifications.report_generator import MonthlyReportGenerator, WeeklyReportGenerator


def test_weekly_and_monthly_reports_generate_and_dispatch(tmp_path):
    history_file = tmp_path / "history.json"
    weekly_dir = tmp_path / "weekly"
    monthly_dir = tmp_path / "monthly"

    with patch("src.notifications.report_generator.ChannelGrowthMonitor.compile_digest", return_value={"error": "offline"}):
        wg = WeeklyReportGenerator(history_file=history_file, reports_dir=weekly_dir)
        w_sum = wg.compile_weekly_summary(days=7)
        assert w_sum["report_type"] == "weekly"
        assert w_sum["days_analyzed"] == 7
        w_md = wg.generate_markdown_report(w_sum)
        assert w_md.exists() and w_md.name.startswith("weekly_report_")
        assert "Weekly Pipeline" in w_md.read_text(encoding="utf-8")
        assert "[WEEKLY REPORT] Wrestling Revolution Pipeline" in wg.generate_html_report(w_sum)

        mg = MonthlyReportGenerator(history_file=history_file, reports_dir=monthly_dir)
        m_sum = mg.compile_monthly_summary(days=30)
        assert m_sum["report_type"] == "monthly"
        assert m_sum["days_analyzed"] == 30
        m_md = mg.generate_markdown_report(m_sum)
        assert m_md.exists() and m_md.name.startswith("monthly_report_")
        assert "Monthly Pipeline" in m_md.read_text(encoding="utf-8")
        assert "[MONTHLY REPORT] Wrestling Revolution Pipeline" in mg.generate_html_report(m_sum)

    sent_subjects = []

    class _FakeNotifier:
        def __init__(self, *args, **kwargs):
            pass

        def send_digest_email(self, subject, html_body, recipients=None):
            sent_subjects.append(subject)
            return True

    with patch("src.notifications.report_generator.GmailNotifier", _FakeNotifier):
        assert wg.send_weekly_report(w_sum, recipients=["addytiwari3@gmail.com"]) is True
        assert mg.send_monthly_report(m_sum, recipients=["addytiwari3@gmail.com"]) is True

    assert len(sent_subjects) == 2
    assert "[WEEKLY REPORT]" in sent_subjects[0] and "Wrestling Revolution" in sent_subjects[0]
    assert "[MONTHLY REPORT]" in sent_subjects[1] and "Wrestling Revolution" in sent_subjects[1]
