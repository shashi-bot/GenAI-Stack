// Optional browser error capture and OTLP traces. No chat or document contents.

import * as Sentry from "@sentry/react";

if (import.meta.env.VITE_SENTRY_DSN) {
  Sentry.init({
    dsn: import.meta.env.VITE_SENTRY_DSN,
    environment: import.meta.env.MODE,
    sendDefaultPii: false,
    tracesSampleRate: 0,
    maxBreadcrumbs: 0,
    beforeSend(event) {
      delete event.request;
      delete event.breadcrumbs;
      return event;
    },
  });
}

if (import.meta.env.VITE_OTEL_EXPORTER_OTLP_ENDPOINT) {
  const [api, core, sdk, zone, instrumentation, xhr, exporter, resources] =
    await Promise.all([
      import("@opentelemetry/api"),
      import("@opentelemetry/core"),
      import("@opentelemetry/sdk-trace"),
      import("@opentelemetry/context-zone"),
      import("@opentelemetry/instrumentation"),
      import("@opentelemetry/instrumentation-xml-http-request"),
      import("@opentelemetry/exporter-trace-otlp-http"),
      import("@opentelemetry/resources"),
    ]);
  const endpoint = import.meta.env.VITE_OTEL_EXPORTER_OTLP_ENDPOINT.replace(
    /\/$/,
    "",
  );
  const traceExporter = new exporter.OTLPTraceExporter({
    url: `${endpoint}/v1/traces`,
  });
  const provider = new sdk.TracerProvider({
    resource: resources.resourceFromAttributes({
      "service.name": "genai-stack-web",
    }),
    sampler: new sdk.TraceIdRatioBasedSampler(0.1),
    spanProcessors: [new sdk.BatchSpanProcessor(traceExporter)],
  });
  api.trace.setGlobalTracerProvider(provider);
  api.context.setGlobalContextManager(new zone.ZoneContextManager().enable());
  api.propagation.setGlobalPropagator(new core.W3CTraceContextPropagator());
  const apiOrigin = new URL(
    import.meta.env.VITE_API_URL || "http://localhost:8000",
  ).origin;
  instrumentation.registerInstrumentations({
    instrumentations: [
      new xhr.XMLHttpRequestInstrumentation({
        propagateTraceHeaderCorsUrls: [apiOrigin],
        ignoreUrls: [endpoint],
      }),
    ],
  });
}
