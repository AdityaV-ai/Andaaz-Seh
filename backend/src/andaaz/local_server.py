"""Local development server: `python -m andaaz.local_server` (or uvicorn andaaz.local_server:app)."""

from __future__ import annotations

import os
from pathlib import Path


def _load_dotenv(path: Path) -> None:
    """Minimal .env support (KEY=VALUE lines); real environment variables win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.split(" #", 1)[0].strip().strip('"').strip("'")
        os.environ.setdefault(key.strip(), value)


_load_dotenv(Path.cwd() / ".env")

from andaaz.api.app import create_app  # noqa: E402
from andaaz.container import default_container  # noqa: E402
from andaaz.logging_setup import configure_logging  # noqa: E402

container = default_container()
configure_logging(container.settings.log_level)
app = create_app(container)


def main() -> None:
    import uvicorn

    host = os.environ.get("ANDAAZ_HOST", "127.0.0.1")
    port = int(os.environ.get("ANDAAZ_PORT", "8000"))
    uvicorn.run(app, host=host, port=port, log_config=None)


if __name__ == "__main__":
    main()
