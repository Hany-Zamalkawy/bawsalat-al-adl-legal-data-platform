"""Google Drive synchronization with folder caching, deduplication, and in-place updates."""

from __future__ import annotations

import logging
import mimetypes
from pathlib import Path

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

logger = logging.getLogger("drive_uploader")
SCOPES = ["https://www.googleapis.com/auth/drive"]


class GoogleDriveUploader:
    """Upload local pipeline artifacts to Google Drive folders using a Service Account."""

    def __init__(self, credentials_file: str | Path = "credentials.json") -> None:
        self.credentials_path = Path(credentials_file)
        self._folder_cache: dict[str, dict[str, str]] = {}
        self.service = self._authenticate()

    def _authenticate(self):
        if not self.credentials_path.exists():
            raise FileNotFoundError(
                f"Credentials file '{self.credentials_path}' not found. "
                "Place your Google Service Account JSON key at the configured path."
            )
        creds = service_account.Credentials.from_service_account_file(
            str(self.credentials_path),
            scopes=SCOPES,
        )
        return build("drive", "v3", credentials=creds, cache_discovery=False)

    def list_files_in_folder(
        self,
        folder_id: str,
        refresh: bool = False,
    ) -> dict[str, str]:
        """Return a cached mapping of {filename: file_id} inside a Drive folder."""
        if not refresh and folder_id in self._folder_cache:
            return self._folder_cache[folder_id]

        existing_files: dict[str, str] = {}
        page_token: str | None = None
        escaped_folder_id = folder_id.replace("'", "\\'")
        query = f"'{escaped_folder_id}' in parents and trashed = false"

        try:
            while True:
                response = (
                    self.service.files()
                    .list(
                        q=query,
                        spaces="drive",
                        fields="nextPageToken, files(id, name)",
                        pageToken=page_token,
                        pageSize=100,
                    )
                    .execute()
                )
                for file_obj in response.get("files", []):
                    existing_files[file_obj["name"]] = file_obj["id"]

                page_token = response.get("nextPageToken")
                if not page_token:
                    break

            logger.info(
                "Indexed %d existing files in Drive folder [%s]",
                len(existing_files),
                folder_id,
            )
            self._folder_cache[folder_id] = existing_files
            return existing_files
        except HttpError as err:
            logger.error("Failed to query Drive folder [%s]: %s", folder_id, err)
            raise

    @retry(
        retry=retry_if_exception_type((HttpError, ConnectionError, TimeoutError, OSError)),
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=2, min=3, max=30),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    def upload_file(
        self,
        file_path: str | Path,
        folder_id: str,
        overwrite: bool = False,
    ) -> str | None:
        """Upload a single file to Google Drive, skipping or updating in place if it exists."""
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {path}")

        file_name = path.name
        existing_files = self.list_files_in_folder(folder_id)

        mime_type, _ = mimetypes.guess_type(str(path))
        media = MediaFileUpload(
            str(path),
            mimetype=mime_type or "application/octet-stream",
            resumable=True,
        )

        if file_name in existing_files:
            existing_id = existing_files[file_name]
            if not overwrite:
                logger.info("Skipping existing Drive file: %s (%s)", file_name, existing_id)
                return existing_id

            logger.info("Updating existing Drive file in place: %s (%s)", file_name, existing_id)
            updated = (
                self.service.files()
                .update(
                    fileId=existing_id,
                    media_body=media,
                    fields="id, name, webViewLink",
                )
                .execute()
            )
            file_id = updated.get("id", existing_id)
            existing_files[file_name] = file_id
            return file_id

        file_metadata = {
            "name": file_name,
            "parents": [folder_id],
        }
        logger.info(
            "Uploading to Drive [%s]: %s (%d bytes)",
            folder_id,
            file_name,
            path.stat().st_size,
        )
        drive_file = (
            self.service.files()
            .create(
                body=file_metadata,
                media_body=media,
                fields="id, name, webViewLink",
            )
            .execute()
        )

        file_id = drive_file.get("id")
        if file_id:
            existing_files[file_name] = file_id
        logger.info("Synced %s -> Drive ID: %s", file_name, file_id)
        return file_id

    def upload_directory(
        self,
        dir_path: str | Path,
        folder_id: str,
        extensions: list[str] | None = None,
        overwrite: bool = False,
    ) -> dict[str, str]:
        """Batch-upload matching files from a local directory to a Google Drive folder."""
        directory = Path(dir_path)
        if not directory.exists():
            return {}

        files = sorted(p for p in directory.iterdir() if p.is_file())
        if extensions:
            allowed_exts = {ext.lower().lstrip(".") for ext in extensions}
            files = [f for f in files if f.suffix.lower().lstrip(".") in allowed_exts]

        if not files:
            return {}

        # Refresh folder listing once before batch upload to avoid N+1 list calls.
        self.list_files_in_folder(folder_id, refresh=True)

        uploaded_map: dict[str, str] = {}
        failed_files: list[str] = []

        for file_item in files:
            try:
                file_id = self.upload_file(file_item, folder_id, overwrite=overwrite)
                if file_id:
                    uploaded_map[file_item.name] = file_id
            except Exception as exc:
                logger.error("Failed uploading %s to Drive: %s", file_item.name, exc)
                failed_files.append(file_item.name)

        if failed_files:
            names = ", ".join(failed_files)
            raise RuntimeError(
                f"Failed to upload {len(failed_files)} file(s) from {directory}: {names}"
            )

        return uploaded_map
