"""Pluggable object storage adapter (Local disk or S3 / MinIO)."""

from __future__ import annotations

import logging
from pathlib import Path

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def store_agreement_bytes(key: str, content: bytes, content_type: str = "application/pdf") -> str:
    settings = get_settings()
    if settings.s3_endpoint_url and settings.s3_access_key and settings.s3_secret_key:
        try:
            import boto3  # type: ignore

            client = boto3.client(
                "s3",
                endpoint_url=settings.s3_endpoint_url,
                aws_access_key_id=settings.s3_access_key,
                aws_secret_access_key=settings.s3_secret_key,
            )
            client.put_object(
                Bucket=settings.s3_bucket,
                Key=key,
                Body=content,
                ContentType=content_type,
            )
            return f"s3://{settings.s3_bucket}/{key}"
        except Exception as exc:
            logger.warning("S3 upload failed (%s); falling back to local disk.", exc)

    upload_root = Path(settings.upload_dir)
    upload_root.mkdir(parents=True, exist_ok=True)
    target = upload_root / key.replace("/", "_")
    target.write_bytes(content)
    return str(target)


def delete_stored_agreement(storage_path: str | None) -> None:
    """Best-effort cleanup of stored agreement bytes on local disk or S3."""
    if not storage_path:
        return
    settings = get_settings()
    if storage_path.startswith("s3://"):
        if not (settings.s3_endpoint_url and settings.s3_access_key and settings.s3_secret_key):
            return
        try:
            import boto3  # type: ignore

            without_scheme = storage_path[len("s3://") :]
            bucket, _, key = without_scheme.partition("/")
            if not bucket or not key:
                return
            client = boto3.client(
                "s3",
                endpoint_url=settings.s3_endpoint_url,
                aws_access_key_id=settings.s3_access_key,
                aws_secret_access_key=settings.s3_secret_key,
            )
            client.delete_object(Bucket=bucket, Key=key)
        except Exception as exc:
            logger.warning("Failed to delete S3 object %s: %s", storage_path, exc)
        return

    try:
        upload_root = Path(settings.upload_dir).resolve()
        target = Path(storage_path).resolve()
        if target.is_relative_to(upload_root) and target.is_file():
            target.unlink(missing_ok=True)
    except Exception as exc:
        logger.warning("Failed to delete local upload %s: %s", storage_path, exc)
