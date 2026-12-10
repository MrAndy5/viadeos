"""Upload an MP4 video to TikTok Inbox (Drafts) via Content Posting API v2."""

import argparse
import time
from pathlib import Path

import requests

from tiktok_auth import get_valid_access_token

INBOX_INIT_URL = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
STATUS_FETCH_URL = "https://open.tiktokapis.com/v2/post/publish/status/fetch/"
SINGLE_CHUNK_MAX_BYTES = 64 * 1024 * 1024  # 64 MB
MULTI_CHUNK_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


def compute_chunks(video_size: int) -> tuple[int, int]:
    """Return (chunk_size, total_chunk_count) matching TikTok's chunking rules."""
    if video_size <= SINGLE_CHUNK_MAX_BYTES:
        return video_size, 1
    total_chunks = video_size // MULTI_CHUNK_SIZE_BYTES
    return MULTI_CHUNK_SIZE_BYTES, total_chunks


def init_inbox_upload(access_token: str, video_size: int) -> tuple[str, str]:
    chunk_size, total_chunks = compute_chunks(video_size)
    resp = requests.post(
        INBOX_INIT_URL,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
        },
        json={
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": video_size,
                "chunk_size": chunk_size,
                "total_chunk_count": total_chunks,
            }
        },
        timeout=30,
    )
    resp.raise_for_status()
    payload = resp.json()
    error = payload.get("error", {})
    if error.get("code") != "ok":
        raise RuntimeError(f"Error al inicializar subida: {payload}")

    data = payload["data"]
    return data["publish_id"], data["upload_url"]


def upload_video_file(upload_url: str, video_path: Path, video_size: int) -> None:
    chunk_size, total_chunks = compute_chunks(video_size)
    with video_path.open("rb") as f:
        for idx in range(total_chunks):
            start = idx * chunk_size
            # Last chunk absorbs any trailing bytes
            if idx == total_chunks - 1:
                chunk = f.read(video_size - start)
            else:
                chunk = f.read(chunk_size)
            end = start + len(chunk) - 1

            resp = requests.put(
                upload_url,
                headers={
                    "Content-Type": "video/mp4",
                    "Content-Length": str(len(chunk)),
                    "Content-Range": f"bytes {start}-{end}/{video_size}",
                },
                data=chunk,
                timeout=120,
            )
            if resp.status_code not in (200, 201, 206):
                raise RuntimeError(
                    f"Error subiendo chunk {idx + 1}/{total_chunks}: "
                    f"{resp.status_code} {resp.text}"
                )
            print(f"Chunk {idx + 1}/{total_chunks} subido ({end + 1}/{video_size} bytes)")


def poll_status(access_token: str, publish_id: str, timeout_sec: int = 120) -> dict:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        resp = requests.post(
            STATUS_FETCH_URL,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=UTF-8",
            },
            json={"publish_id": publish_id},
            timeout=30,
        )
        resp.raise_for_status()
        payload = resp.json()
        data = payload.get("data", {})
        status = data.get("status")
        print(f"Estado actual: {status}")

        if status in ("SEND_TO_USER_INBOX", "PUBLISH_COMPLETE"):
            return data
        if status == "FAILED":
            raise RuntimeError(f"TikTok rechazó el video: {payload}")

        time.sleep(4)

    raise TimeoutError(f"Tiempo de espera agotado consultando publish_id={publish_id}")


def upload_to_inbox(video_path: Path) -> None:
    if not video_path.exists() or not video_path.is_file():
        raise FileNotFoundError(f"No se encontró el archivo: {video_path}")

    video_size = video_path.stat().st_size
    if video_size == 0:
        raise ValueError("El archivo de video está vacío.")

    access_token = get_valid_access_token()
    print(f"Inicializando subida a borradores para {video_path.name} ({video_size} bytes)...")
    publish_id, upload_url = init_inbox_upload(access_token, video_size)
    print(f"publish_id: {publish_id}")

    upload_video_file(upload_url, video_path, video_size)
    result = poll_status(access_token, publish_id)
    print(f"Listo! Video enviado a tu bandeja/borradores de TikTok: {result}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Sube un video MP4 a los borradores (Inbox) de TikTok."
    )
    parser.add_argument("video", type=Path, help="Ruta al archivo .mp4")
    args = parser.parse_args()
    upload_to_inbox(args.video)


if __name__ == "__main__":
    main()
