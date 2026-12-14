from opentelemetry import trace

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider

from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
)

from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
    OTLPSpanExporter,
)


def configure_tracing(
    service_name: str,
    enabled: bool = False,
    endpoint: str | None = None,
) -> None:
    """
    Configure the global OpenTelemetry tracer provider.
    """

    if not enabled:
        return

    resource = Resource.create(
        {
            "service.name": service_name,
        }
    )

    provider = TracerProvider(resource=resource)

    if endpoint:
        exporter = OTLPSpanExporter(
            endpoint=endpoint,
            insecure=True,
        )
    else:
        # Useful for local development.
        exporter = ConsoleSpanExporter()

    provider.add_span_processor(
        BatchSpanProcessor(exporter)
    )

    trace.set_tracer_provider(provider)


def get_tracer(name: str = "evalforge"):
    return trace.get_tracer(name)