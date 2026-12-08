"""Cache model IDs only, never messages or credentials. Redis is optional."""
import hashlib
import json
import os
import threading
import time
from collections import OrderedDict

_lock = threading.Lock()
_local = OrderedDict()
_redis = None


def cached_catalog(provider, credential, fetch):
    global _redis
    key = "naml:catalog:v1:" + hashlib.sha256((provider + ":" + (credential or "")).encode()).hexdigest()
    with _lock:  # single-flight for concurrent catalog refreshes in this process
        if key in _local and _local[key][0] > time.monotonic():
            return list(_local[key][1])
        client = None
        if os.getenv("REDIS_URL"):
            try:
                import redis
                if _redis is None:
                    _redis = redis.Redis.from_url(os.environ["REDIS_URL"], socket_connect_timeout=1, socket_timeout=1, decode_responses=True)
                client = _redis
                value = client.get(key)
                if value:
                    result = json.loads(value)
                    if isinstance(result, list) and all(isinstance(v, str) for v in result):
                        _remember(key, result)
                        return result
            except Exception:
                client = None  # provider stays usable when cache is down
        result = fetch()
        _remember(key, result)
        if client is not None:
            try:
                client.setex(key, 300, json.dumps(result))
            except Exception:
                pass
        return list(result)


def _remember(key, result):
    _local[key] = (time.monotonic() + 60, list(result))
    _local.move_to_end(key)
    while len(_local) > 32:
        _local.popitem(last=False)
