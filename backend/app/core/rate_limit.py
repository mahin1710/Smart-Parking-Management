import time
from collections import defaultdict
from fastapi import Request
from app.core.config import get_settings
from app.core.exceptions import RateLimitException

settings = get_settings()

# In-memory fallback store for environments without Redis running
_local_buckets: dict[str, list[float]] = defaultdict(list)


async def check_rate_limit(request: Request, key_prefix: str = "rl", max_requests: int = 60, window_seconds: int = 60) -> None:
    client_ip = request.client.host if request.client else "unknown"
    key = f"{key_prefix}:{client_ip}"
    now = time.time()
    cutoff = now - window_seconds

    bucket = [t for t in _local_buckets[key] if t > cutoff]
    if len(bucket) >= max_requests:
        raise RateLimitException(detail="Rate limit exceeded. Please try again shortly.")
    bucket.append(now)
    _local_buckets[key] = bucket
