"""Shared fixed-window admission control, atomic across API instances."""
import hashlib
import time
from fastapi import HTTPException
from agent_system.core.database import get_database


def allow(subject, category, limit, window=60):
    timestamp = time.time()
    slot = int(timestamp // window)
    bucket = hashlib.sha256(f"{category}:{subject}:{slot}".encode()).hexdigest()
    db = get_database()
    with db.connection(write=True) as conn:
        row = db.execute(conn, "INSERT INTO naml_rate_limits (bucket,count,expires_at) VALUES (?,1,?) ON CONFLICT (bucket) DO UPDATE SET count=naml_rate_limits.count+1 RETURNING count", (bucket, (slot + 1) * window)).fetchone()
        # Indexed cleanup keeps the bounded windows from growing forever.
        db.execute(conn, "DELETE FROM naml_rate_limits WHERE expires_at<?", (timestamp - window,))
    if row[0] > limit:
        raise HTTPException(429, "طلبات كثيرة. انتظر قليلًا ثم أعد المحاولة.", headers={"Retry-After": str(max(1, int((slot + 1) * window - timestamp)))})
