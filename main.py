"""CLI entrypoint for the local Egyptian legal scraping, validation, and Google Drive pipeline."""

from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

from alerts import AlertManager
from config import BASE_DIR, LocalPipelineConfig, setup_logging
from drive_uploader import GoogleDriveUploader
from git_manager import GitPipelineManager
from local_scraper import PROCESSED_DATA_DIR, RAW_DATA_DIR, run_local_scraping

logger = logging.getLogger("main_pipeline")


def _sync_to_google_drive(
    cred_file: Path,
    raw_folder_id: str,
    processed_folder_id: str,
) -> tuple[int, list[str]]:
    """Sync local raw and processed directories to Google Drive and return (count, errors)."""
    synced_count = 0
    errors: list[str] = []

    try:
        uploader = GoogleDriveUploader(credentials_file=cred_file)
    except Exception as exc:
        return 0, [f"Drive authentication: {exc}"]

    if raw_folder_id:
        try:
            synced_raw = uploader.upload_directory(
                dir_path=RAW_DATA_DIR,
                folder_id=raw_folder_id,
                extensions=[".pdf", ".txt"],
            )
            synced_count += len(synced_raw)
        except Exception as exc:
            errors.append(f"Raw files: {exc}")

    if processed_folder_id:
        try:
            synced_processed = uploader.upload_directory(
                dir_path=PROCESSED_DATA_DIR,
                folder_id=processed_folder_id,
                extensions=[".json", ".xlsx", ".csv"],
            )
            synced_count += len(synced_processed)
        except Exception as exc:
            errors.append(f"Processed files: {exc}")

    return synced_count, errors


def _format_summary(
    total_records: int,
    passed_count: int,
    total_articles: int,
    ocr_count: int,
    synced_files_count: int,
    git_commit_hash: str | None,
    duration: float,
    saved_files: dict[str, Path],
) -> str:
    lines = [
        "",
        "Mizan / Bawsalat Al-Adl — Legal Data Pipeline Summary",
        "-" * 58,
        f"Laws extracted            : {total_records}",
        f"Quality checks passed     : {passed_count}",
        f"Articles parsed           : {total_articles}",
        f"OCR documents             : {ocr_count}",
        f"Files synced to Drive     : {synced_files_count}",
        f"Git commit                : {git_commit_hash or 'Skipped'}",
        f"Execution time            : {duration:.2f} s",
    ]
    if saved_files:
        lines.append("-" * 58)
        lines.append("Local outputs:")
        for fmt, path in saved_files.items():
            lines.append(f"  [{fmt.upper():5s}] {path}")
    lines.append("-" * 58)
    return "\n".join(lines)


def run_pipeline(
    limit_per_category: int = LocalPipelineConfig.LIMIT_PER_CATEGORY,
    max_pages: int = LocalPipelineConfig.MAX_PAGES,
    skip_upload: bool = False,
    credentials_path: str = LocalPipelineConfig.GOOGLE_CREDENTIALS_PATH,
    auto_commit: bool = False,
) -> int:
    """Execute scraping, quality verification, optional Drive sync, and summary reporting."""
    start_time = time.perf_counter()
    alerter = AlertManager()

    logger.info("Starting Egyptian legal data pipeline...")

    try:
        logger.info("[Step 1/3] Scraping and parsing legal records...")
        records, saved_files = run_local_scraping(
            limit_per_category=limit_per_category,
            max_pages=max_pages,
        )
    except Exception as exc:
        logger.critical("Scraping phase failed: %s", exc, exc_info=True)
        alerter.notify_failure(str(exc), stage="Web Scraping & Parsing")
        return 1

    logger.info("[Step 2/3] Running data quality checks...")
    passed_records = [record for record in records if record.quality_passed]
    ocr_count = sum(1 for record in records if record.is_ocr)
    total_articles = sum(len(record.articles) for record in records)

    logger.info(
        "Quality check finished: %d/%d laws passed, %d articles parsed (OCR used: %d).",
        len(passed_records),
        len(records),
        total_articles,
        ocr_count,
    )

    synced_files_count = 0
    drive_sync_failed = False
    cred_file = Path(credentials_path)
    if not cred_file.is_absolute():
        cred_file = BASE_DIR / cred_file

    if skip_upload:
        logger.info("[Step 3/3] Google Drive upload skipped via --skip-upload.")
    elif not cred_file.exists():
        logger.warning(
            "[Step 3/3] Credentials file '%s' not found; outputs saved locally in %s and %s.",
            cred_file,
            RAW_DATA_DIR,
            PROCESSED_DATA_DIR,
        )
    else:
        raw_folder_id = LocalPipelineConfig.GDRIVE_RAW_FOLDER_ID
        processed_folder_id = LocalPipelineConfig.GDRIVE_PROCESSED_FOLDER_ID

        if not raw_folder_id and not processed_folder_id:
            logger.warning(
                "[Step 3/3] GDRIVE_RAW_FOLDER_ID and GDRIVE_PROCESSED_FOLDER_ID are unset; skipping upload."
            )
        else:
            logger.info("[Step 3/3] Synchronizing outputs with Google Drive...")
            synced_files_count, drive_errors = _sync_to_google_drive(
                cred_file=cred_file,
                raw_folder_id=raw_folder_id,
                processed_folder_id=processed_folder_id,
            )
            if drive_errors:
                drive_sync_failed = True
                error_msg = "; ".join(drive_errors)
                logger.error("Google Drive upload failed: %s", error_msg)
                alerter.notify_failure(error_msg, stage="Google Drive Upload")
            else:
                logger.info("Google Drive sync finished (%d files).", synced_files_count)

    git_commit_hash: str | None = None
    if auto_commit:
        try:
            gm = GitPipelineManager()
            if gm.is_git_repo() and gm.stage_pipeline_files():
                git_commit_hash = gm.commit_changes(
                    f"chore(pipeline): sync run ({len(passed_records)} laws processed)"
                )
        except Exception as git_err:
            logger.warning("Automated Git commit skipped: %s", git_err)

    duration = time.perf_counter() - start_time
    print(
        _format_summary(
            total_records=len(records),
            passed_count=len(passed_records),
            total_articles=total_articles,
            ocr_count=ocr_count,
            synced_files_count=synced_files_count,
            git_commit_hash=git_commit_hash,
            duration=duration,
            saved_files=saved_files,
        )
    )

    if drive_sync_failed:
        return 1

    alerter.notify_success(
        processed_count=len(passed_records),
        synced_count=synced_files_count,
        runtime_sec=duration,
        rejected_count=len(records) - len(passed_records),
    )
    return 0


def positive_int(value: str) -> int:
    """Validate positive integer CLI arguments."""
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return parsed


def main() -> None:
    setup_logging()
    parser = argparse.ArgumentParser(description="Mizan Egyptian Legal Data Pipeline CLI")
    parser.add_argument(
        "--limit",
        type=positive_int,
        default=LocalPipelineConfig.LIMIT_PER_CATEGORY,
        help="Maximum records to scrape per legal category.",
    )
    parser.add_argument(
        "--pages",
        type=positive_int,
        default=LocalPipelineConfig.MAX_PAGES,
        help="Maximum listing pages to traverse per category.",
    )
    parser.add_argument(
        "--skip-upload",
        action="store_true",
        help="Skip Google Drive upload step.",
    )
    parser.add_argument(
        "--credentials",
        type=str,
        default=LocalPipelineConfig.GOOGLE_CREDENTIALS_PATH,
        help="Path to Google Service Account credentials JSON file.",
    )
    parser.add_argument(
        "--auto-commit",
        action="store_true",
        help="Commit tracked repository updates automatically after a clean run.",
    )
    args = parser.parse_args()

    exit_code = run_pipeline(
        limit_per_category=args.limit,
        max_pages=args.pages,
        skip_upload=args.skip_upload,
        credentials_path=args.credentials,
        auto_commit=args.auto_commit,
    )
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
