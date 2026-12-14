"""Bronze-layer uploader for archiving raw JSON and PDF files in Google Cloud Storage."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from google.api_core.exceptions import NotFound
from google.cloud import storage
from google.oauth2 import service_account

from config import GCPConfig
from text_utils import build_cached_pdf_name, sanitize_filename

logger = logging.getLogger(__name__)


class GCSUploader:
    """Manage raw legal JSON and PDF uploads to the GCS Bronze bucket."""

    def __init__(
        self,
        bucket_name: str | None = None,
        key_path: str | Path | None = None,
    ) -> None:
        self.bucket_name = bucket_name or GCPConfig.RAW_BUCKET
        key_file = Path(key_path or GCPConfig.SERVICE_ACCOUNT_KEY)

        if key_file.exists():
            credentials = service_account.Credentials.from_service_account_file(
                str(key_file),
                scopes=["https://www.googleapis.com/auth/cloud-platform"],
            )
            self._client = storage.Client(
                project=GCPConfig.PROJECT_ID,
                credentials=credentials,
            )
            logger.info("GCS client initialized with service account key: %s", key_file)
        else:
            self._client = storage.Client(project=GCPConfig.PROJECT_ID)
            logger.info("GCS client initialized with Application Default Credentials.")

        self._bucket = self._client.bucket(self.bucket_name)

    def _blob(self, gcs_path: str) -> storage.Blob:
        return self._bucket.blob(gcs_path)

    @staticmethod
    def _gcs_json_path(year: int | str, law_number: str) -> str:
        safe_num = sanitize_filename(str(law_number))
        return f"{GCPConfig.RAW_JSON_PREFIX}/{year}/{safe_num}.json"

    @staticmethod
    def _gcs_pdf_path(year: int | str, law_number: str) -> str:
        safe_num = sanitize_filename(str(law_number))
        return f"{GCPConfig.RAW_PDF_PREFIX}/{year}/{safe_num}.pdf"

    def upload_json(
        self,
        law_dict: dict[str, Any],
        law_number: str,
        year: int,
        overwrite: bool = False,
    ) -> str:
        """Serialize a law dictionary to UTF-8 JSON and upload it to GCS."""
        gcs_path = self._gcs_json_path(year, law_number)
        blob = self._blob(gcs_path)
        uri = f"gs://{self.bucket_name}/{gcs_path}"

        if not overwrite and blob.exists():
            logger.debug("JSON blob already exists, skipping: %s", uri)
            raise FileExistsError(f"Blob already exists: {uri}")

        payload = json.dumps(law_dict, ensure_ascii=False, indent=2)
        blob.upload_from_string(
            payload,
            content_type="application/json; charset=utf-8",
        )
        logger.info("Uploaded JSON -> %s (%d bytes)", uri, len(payload.encode("utf-8")))
        return uri

    def upload_pdf(
        self,
        local_pdf_path: Path,
        law_number: str,
        year: int,
        overwrite: bool = False,
    ) -> str:
        """Upload a cached local PDF file to GCS."""
        if not local_pdf_path.exists():
            raise FileNotFoundError(f"PDF not found: {local_pdf_path}")

        gcs_path = self._gcs_pdf_path(year, law_number)
        blob = self._blob(gcs_path)
        uri = f"gs://{self.bucket_name}/{gcs_path}"

        if not overwrite and blob.exists():
            logger.debug("PDF blob already exists, skipping: %s", uri)
            raise FileExistsError(f"Blob already exists: {uri}")

        blob.upload_from_filename(
            str(local_pdf_path),
            content_type="application/pdf",
        )
        logger.info("Uploaded PDF -> %s", uri)
        return uri

    def upload_jsonl(
        self,
        local_jsonl_path: Path,
        gcs_subfolder: str = "batches",
    ) -> str:
        """Upload a bulk JSONL batch file to GCS."""
        if not local_jsonl_path.exists():
            raise FileNotFoundError(f"JSONL file not found: {local_jsonl_path}")

        gcs_path = f"{GCPConfig.RAW_JSON_PREFIX}/{gcs_subfolder}/{local_jsonl_path.name}"
        blob = self._blob(gcs_path)
        blob.upload_from_filename(
            str(local_jsonl_path),
            content_type="application/x-ndjson",
        )
        uri = f"gs://{self.bucket_name}/{gcs_path}"
        logger.info("Uploaded JSONL batch -> %s", uri)
        return uri

    def list_uploaded_keys(self) -> set[tuple[str, str]]:
        """Return (law_number, year) pairs already stored under the raw JSON prefix."""
        prefix = f"{GCPConfig.RAW_JSON_PREFIX}/"
        keys: set[tuple[str, str]] = set()
        for blob in self._client.list_blobs(self.bucket_name, prefix=prefix):
            parts = blob.name.removeprefix(prefix).split("/")
            if len(parts) == 2 and parts[0] != "batches":
                year_str, filename = parts
                law_number = filename.removesuffix(".json")
                keys.add((law_number, year_str))
        logger.info("Found %d existing JSON blobs in GCS.", len(keys))
        return keys

    def ensure_bucket_exists(self) -> None:
        """Create the configured GCS bucket if it does not exist yet."""
        try:
            self._client.get_bucket(self.bucket_name)
            logger.info("Verified GCS bucket exists: %s", self.bucket_name)
        except NotFound:
            bucket = self._client.create_bucket(
                self.bucket_name,
                location=GCPConfig.BUCKET_LOCATION,
            )
            logger.info("Created GCS bucket: %s", bucket.name)


def upload_laws_to_gcs(
    laws: list[dict[str, Any]],
    cache_dir: Path | None = None,
    overwrite: bool = False,
    uploader: GCSUploader | None = None,
) -> dict[str, Any]:
    """
    Batch-upload law JSON payloads and locally cached PDFs to GCS.

    Returns both list fields ('json_uris', 'pdf_uris') and key-indexed maps
    ('json_uri_map', 'pdf_uri_map') keyed by '<law_number>/<year>'.
    """
    client = uploader or GCSUploader()
    client.ensure_bucket_exists()

    json_uris: list[str] = []
    pdf_uris: list[str] = []
    json_uri_map: dict[str, str] = {}
    pdf_uri_map: dict[str, str] = {}

    for law in laws:
        law_number = str(law["law_number"])
        year = int(law["year"])
        record_key = f"{law_number}/{year}"

        try:
            uri = client.upload_json(law, law_number, year, overwrite=overwrite)
            json_uris.append(uri)
            json_uri_map[record_key] = uri
        except FileExistsError:
            gcs_path = client._gcs_json_path(year, law_number)
            json_uri_map[record_key] = f"gs://{client.bucket_name}/{gcs_path}"

        if cache_dir and law.get("pdf_url"):
            local_pdf = cache_dir / str(year) / build_cached_pdf_name(year, law_number)
            if local_pdf.exists():
                try:
                    uri = client.upload_pdf(local_pdf, law_number, year, overwrite=overwrite)
                    pdf_uris.append(uri)
                    pdf_uri_map[record_key] = uri
                except FileExistsError:
                    gcs_path = client._gcs_pdf_path(year, law_number)
                    pdf_uri_map[record_key] = f"gs://{client.bucket_name}/{gcs_path}"

    logger.info("GCS upload complete: %d JSON, %d PDF", len(json_uris), len(pdf_uris))
    return {
        "json_uris": json_uris,
        "pdf_uris": pdf_uris,
        "json_uri_map": json_uri_map,
        "pdf_uri_map": pdf_uri_map,
    }
