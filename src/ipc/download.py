"""Download the official INDEC CPI file and record where and when it came from."""

import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

URL = "https://www.indec.gob.ar/ftp/cuadros/economia/serie_ipc_divisiones.csv"


def download(dest_dir: Path, url: str = URL) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / Path(url).name
    request = urllib.request.Request(url, headers={"User-Agent": "portfolio-inflacion-indec/0.1"})
    with urllib.request.urlopen(request, timeout=60) as response:
        body = response.read()
        last_modified = response.headers.get("Last-Modified")
    target.write_bytes(body)
    meta = {
        "url": url,
        "last_modified": last_modified,
        "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "bytes": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
    }
    (dest_dir / "metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return target
