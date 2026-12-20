import socket
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Request

from app.schemas.common import ok_response

START_TIME = time.monotonic()


def _get_lan_urls(port: int) -> list[str]:
    urls: list[str] = []
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, family=socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and f"http://{ip}:{port}" not in urls:
                urls.append(f"http://{ip}:{port}")
    except OSError:
        pass

    # Fallback: connect UDP socket to discover primary outbound LAN interface IP
    if not urls:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))
                ip = s.getsockname()[0]
                if not ip.startswith("127."):
                    urls.append(f"http://{ip}:{port}")
        except OSError:
            pass

    return urls


router = APIRouter(prefix="/api/system", tags=["system"])


@router.get("/health")
def health():
    return ok_response(
        {
            "status": "healthy",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )


@router.get("/info")
def system_info(request: Request):
    settings = request.app.state.settings
    return ok_response(
        {
            "name": "Fit & Flow",
            "version": "0.2.0",
            "backend": "FastAPI (Python)",
            "port": settings.port,
            "lanUrls": _get_lan_urls(settings.port),
            "uptimeSeconds": int(time.monotonic() - START_TIME),
            "dbPath": str(settings.db_path),
        }
    )
