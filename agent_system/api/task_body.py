from fastapi import HTTPException
from starlette.responses import JSONResponse

# Three MiB encoded as JSON plus the existing task and reference fields.
MAX_BODY = 5 * 1024 * 1024
TOO_LARGE = "حجم الرسالة كبير. الحد الإجمالي للصور ثلاثة ميغابايت."


class LimitTaskBody:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST" or scope["path"].rstrip("/") != "/api/task":
            return await self.app(scope, receive, send)
        length = dict(scope["headers"]).get(b"content-length", b"")
        if length.isdigit() and int(length) > MAX_BODY:
            return await JSONResponse({"detail": TOO_LARGE}, status_code=413)(scope, receive, send)
        size = 0

        async def limited_receive():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > MAX_BODY:
                raise HTTPException(413, TOO_LARGE)
            return message

        return await self.app(scope, limited_receive, send)
