"""Unit tests for Google Drive sync, GCS uploader, DB loader helpers, alerts, and Git safety."""

import uuid
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from alerts import AlertManager
from db_loader import DBLoader, normalize_category, normalize_status
from drive_uploader import GoogleDriveUploader
from gcp_storage import upload_laws_to_gcs
from git_manager import _is_sensitive_path
from text_utils import build_cached_pdf_name


def test_db_enum_normalization():
    assert normalize_category("قرار رئاسي") == "قرار"
    assert normalize_category("قرار وزاري") == "قرار"
    assert normalize_category("اتفاقية دولية") == "اتفاقية"
    assert normalize_category("لائحة") == "لائحة"
    assert normalize_category("تصنيف غير معروف") == "أخرى"

    assert normalize_status("ملغي") == "ملغي"
    assert normalize_status("غير محدد") == "ساري"


def test_db_loader_counts_failed_law_when_article_upsert_raises():
    loader = DBLoader(dsn="postgresql://user:pass@localhost:5432/test")
    rolled_back = False

    @contextmanager
    def fake_cursor():
        nonlocal rolled_back
        cur = MagicMock()
        cur.fetchone.return_value = {"law_id": uuid.uuid4()}
        try:
            yield cur
        except Exception:
            rolled_back = True
            raise

    loader.cursor = fake_cursor  # type: ignore[method-assign]

    with patch.object(
        DBLoader,
        "_execute_upsert_articles",
        side_effect=RuntimeError("simulated constraint failure"),
    ):
        stats = loader.load_laws(
            [
                {
                    "law_number": "14",
                    "year": 2025,
                    "title": "قانون العمل",
                    "articles": [{"article_number": "1", "content": "نص"}],
                }
            ]
        )

    assert rolled_back is True
    assert stats == {"loaded": 0, "articles_total": 0, "failed": 1}


def test_drive_uploader_caches_folder_listing_and_updates_in_place(tmp_path: Path):
    file_a = tmp_path / "doc_a.txt"
    file_b = tmp_path / "doc_b.txt"
    file_a.write_text("existing content", encoding="utf-8")
    file_b.write_text("new content", encoding="utf-8")

    uploader = GoogleDriveUploader.__new__(GoogleDriveUploader)
    uploader.credentials_path = tmp_path / "credentials.json"
    uploader._folder_cache = {}

    files_resource = MagicMock()
    files_resource.list.return_value.execute.return_value = {
        "files": [{"id": "existing_id_1", "name": "doc_a.txt"}],
    }
    files_resource.create.return_value.execute.return_value = {"id": "created_id_2"}
    files_resource.update.return_value.execute.return_value = {"id": "existing_id_1"}

    service_mock = MagicMock()
    service_mock.files.return_value = files_resource
    uploader.service = service_mock

    with patch("drive_uploader.MediaFileUpload", return_value=MagicMock()):
        synced = uploader.upload_directory(tmp_path, folder_id="folder_123", extensions=[".txt"])
        assert synced == {"doc_a.txt": "existing_id_1", "doc_b.txt": "created_id_2"}
        # Folder listing was fetched once for the entire directory batch, not per file.
        assert files_resource.list.call_count == 1
        assert files_resource.create.call_count == 1
        assert files_resource.delete.call_count == 0

        # Overwriting updates the existing file ID in place instead of deleting it.
        updated_id = uploader.upload_file(file_a, folder_id="folder_123", overwrite=True)
        assert updated_id == "existing_id_1"
        assert files_resource.update.call_count == 1
        assert files_resource.delete.call_count == 0


def test_upload_laws_to_gcs_matches_sanitized_pdf_filenames(tmp_path: Path):
    law_number = "14/2025"
    year = 2025
    year_cache = tmp_path / str(year)
    year_cache.mkdir()
    cached_pdf = year_cache / build_cached_pdf_name(year, law_number)
    cached_pdf.write_bytes(b"%PDF-1.4 sample")

    fake_uploader = MagicMock()
    fake_uploader.bucket_name = "egypt-laws-raw-data"
    fake_uploader.upload_json.return_value = "gs://egypt-laws-raw-data/raw/json/2025/14_2025.json"
    fake_uploader.upload_pdf.return_value = "gs://egypt-laws-raw-data/raw/pdf/2025/14_2025.pdf"

    result = upload_laws_to_gcs(
        laws=[{"law_number": law_number, "year": year, "pdf_url": "https://example.com/a.pdf"}],
        cache_dir=tmp_path,
        uploader=fake_uploader,
    )

    assert result["json_uri_map"]["14/2025/2025"].endswith("14_2025.json")
    assert result["pdf_uri_map"]["14/2025/2025"].endswith("14_2025.pdf")
    fake_uploader.upload_pdf.assert_called_once_with(cached_pdf, law_number, year, overwrite=False)


def test_alert_manager_noop_when_unconfigured_and_escapes_html():
    alerter = AlertManager(telegram_token="", telegram_chat_id="", slack_webhook_url="")
    assert alerter.send_telegram("test") is False
    assert alerter.send_slack("test") is False

    captured_messages: list[str] = []
    alerter.send_telegram = lambda msg: (captured_messages.append(msg) or True)  # type: ignore[method-assign]
    alerter.notify_failure("<script>bad</script>", stage="Stage & <Check>")

    assert len(captured_messages) == 1
    assert "&lt;script&gt;bad&lt;/script&gt;" in captured_messages[0]
    assert "Stage &amp; &lt;Check&gt;" in captured_messages[0]


@pytest.mark.parametrize(
    ("git_path", "expected_sensitive"),
    [
        ("credentials.json", True),
        ("gcp_key.json", True),
        (".env", True),
        (".env.production", True),
        ("raw_data/law_1.pdf", True),
        ("processed_data/export.xlsx", True),
        ("certs/private.pem", True),
        (".env.example", False),
        (".env.local.example", False),
        ("Datasets/egypt_citizen_law_seed.jsonl", False),
        ("scraper.py", False),
    ],
)
def test_git_sensitive_path_guard(git_path: str, expected_sensitive: bool):
    assert _is_sensitive_path(git_path) is expected_sensitive
