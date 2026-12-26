import os
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import HTTPException, Request

RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))

_lock = threading.Lock()
_buckets: Dict[str, Deque[float]] = defaultdict(deque)


def check_rate_limit(request: Request, identity: str = "anon") -> None:
    """Simple sliding-window rate limiter per client IP + identity."""
    if RATE_LIMIT_PER_MINUTE <= 0:
        return
    client_host = request.client.host if request.client else "unknown"
    key = f"{client_host}:{identity}"
    now = time.monotonic()
    cutoff = now - 60.0

    with _lock:
        dq = _buckets[key]
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= RATE_LIMIT_PER_MINUTE:
            raise HTTPException(
                status_code=429,
                detail=f"Rate limit exceeded ({RATE_LIMIT_PER_MINUTE} requests/min). Please wait a moment.",
            )
        dq.append(now)
