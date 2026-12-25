"""Enforce body budgets before FastAPI parses JSON or spools multipart data."""
import json
import logging
import time
from starlette.requests import Request, ClientDisconnect
from starlette.responses import JSONResponse

logger = logging.getLogger("uvicorn.error")


class RequestLimits:
    def __init__(self, app, public):
        self.app = app
        self.public = public
        self.busy = False

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request = Request(scope, receive)
        path = scope["path"].rstrip("/")
        vision = path.endswith(("/vision/analyze", "/vision/combined", "/map/photo-nearby"))
        start = time.monotonic()

        async def respond(message):
            if message["type"] == "http.response.start":
                message["headers"].extend([(b"x-content-type-options", b"nosniff"),
                                           (b"x-frame-options", b"DENY"),
                                           (b"cache-control", b"no-store")])
                logger.info(json.dumps({"method": request.method, "status": message["status"],
                                        "endpoint": getattr(scope.get("endpoint"), "__name__", "other"),
                                        "ms": round((time.monotonic()-start)*1000, 1)}))
            await send(message)

        async def deny(code, reason):
            await JSONResponse({"detail":reason}, status_code=code)(scope, receive, respond)

        if self.public and (path.endswith("/audit/routes") or
                (request.method == "POST" and not (path in {
                    "/v1/routes", "/v1/routes/alternatives", "/v1/routes/whatif",
                    "/v1/routes/compare"
                } or path.endswith("/review")))):
            return await deny(403, "Read-only demo")
        if request.method != "POST":
            return await self.app(scope, receive, respond)
        if request.headers.get("sec-fetch-site") == "cross-site":
            return await deny(403, "Cross-site upload rejected")
        if vision and self.busy:
            return await deny(429, "Inference busy")
        limit = 64*1024 if self.public else 6*1024*1024
        data = bytearray()
        try:
            async for chunk in request.stream():
                if len(data)+len(chunk)>limit:
                    return await deny(413, "Request too large")
                data.extend(chunk)
        except ClientDisconnect:
            return

        async def replay():
            nonlocal data
            if data is None:
                return await receive()
            body, data = bytes(data), None
            return {"type":"http.request", "body":body, "more_body":False}

        if vision:
            if self.busy:
                return await deny(429, "Inference busy")
            self.busy = True
        try:
            await self.app(scope, replay, respond)
        finally:
            if vision:
                self.busy = False
