import requests
from pathlib import Path

UPLOAD_URL = "https://catbox.moe/user/api.php"
MAX_RETRIES = 3

UPLOAD_HEADERS = {
    "accept": "application/json",
    "accept-language": "en;q=0.8",
    "cache-control": "no-cache",
    "dnt": "1",
    "origin": "https://catbox.moe",
    "referer": "https://catbox.moe/",
    "sec-ch-ua": '"Chromium";v="146", "Not-A.Brand";v="24", "Google Chrome";v="146"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
    "sec-gpc": "1",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36",
    "x-requested-with": "XMLHttpRequest",
}

DOWNLOAD_HEADERS = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "accept-language": "en;q=0.8",
    "dnt": "1",
    "sec-ch-ua": '"Chromium";v="146", "Not-A.Brand";v="24", "Google Chrome";v="146"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "sec-fetch-dest": "document",
    "sec-fetch-mode": "navigate",
    "sec-fetch-site": "none",
    "sec-fetch-user": "?1",
    "sec-gpc": "1",
    "upgrade-insecure-requests": "1",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36",
}


def upload_file(file_path: Path) -> str:
    """Upload a file to catbox.moe. Returns the file URL."""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            with open(file_path, "rb") as f:
                files = {"fileToUpload": (file_path.name, f)}
                payload = {"reqtype": "fileupload"}
                resp = requests.post(
                    UPLOAD_URL,
                    data=payload,
                    files=files,
                    headers=UPLOAD_HEADERS,
                    timeout=600,
                )
            if resp.status_code == 200 and resp.text.startswith("https://"):
                return resp.text.strip()
            raise RuntimeError(
                f"Upload failed (status={resp.status_code}): {resp.text[:200]}"
            )
        except Exception as e:
            if attempt == MAX_RETRIES:
                raise RuntimeError(
                    f"Upload failed after {MAX_RETRIES} attempts: {e}"
                ) from e
            print(f"  Retry {attempt}/{MAX_RETRIES}: {e}")
    raise RuntimeError("Unreachable")


def download_file(url: str, output_path: Path) -> None:
    """Download a file from catbox.moe URL."""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(url, headers=DOWNLOAD_HEADERS, timeout=600, stream=True)
            if resp.status_code != 200:
                raise RuntimeError(f"Download failed (status={resp.status_code})")
            with open(output_path, "wb") as f:
                for chunk in resp.iter_content(chunk_size=8 * 1024 * 1024):
                    f.write(chunk)
            return
        except Exception as e:
            if attempt == MAX_RETRIES:
                raise RuntimeError(
                    f"Download failed after {MAX_RETRIES} attempts: {e}"
                ) from e
            print(f"  Retry {attempt}/{MAX_RETRIES}: {e}")
