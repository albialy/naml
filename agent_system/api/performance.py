"""Static caching and request timing, without logging messages, URLs or tokens."""
import logging
import time
import uuid
from starlette.datastructures import MutableHeaders
from fastapi.staticfiles import StaticFiles

log = logging.getLogger("naml.performance")

class CachedAssets(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if response.status_code in (200, 304):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response

class RequestTiming:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        start = time.perf_counter()
        request_id = uuid.uuid4().hex
        status = 500
        async def timed_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers["Server-Timing"] = f"app;dur={(time.perf_counter()-start)*1000:.1f}"
            await send(message)
        try:
            await self.app(scope, receive, timed_send)
        finally:
            duration = (time.perf_counter() - start) * 1000
            if duration >= 500 or status >= 500:
                route = getattr(scope.get("route"), "path", "unmatched")
                log.warning("request id=%s route=%s method=%s status=%s duration_ms=%.1f", request_id, route, scope["method"], status, duration)


def configure_tracing(app):
    import os
    if os.getenv("NAML_OTEL_ENABLED", "false").lower() != "true":
        return
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.sdk.trace.sampling import TraceIdRatioBased
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    provider = TracerProvider(resource=Resource.create({"service.name": "naml-api"}), sampler=TraceIdRatioBased(float(os.getenv("NAML_TRACE_SAMPLE_RATE", "0.1"))))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(timeout=5)))
    trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider, excluded_urls="health,assets/.*", http_capture_headers_server_request=[], http_capture_headers_server_response=[])
