# The Symbolic World SPARQL endpoint: Oxigraph, read-only, with the release's
# Turtle baked into the image at build time. Run ./prepare.sh first: it copies
# the three export files into data/ and checks their sha256.
#
# The default graph holds symbolicworld-graph.ttl, so a query over it returns
# what the same query returns on the download. The ontology and the VoID sit
# in named graphs named by their download URLs.
#
# serve-read-only answers writes on /update, /sparql and /store with 403.
# --cors allows reads from any origin. --timeout-s cancels a query after 30 s.
# Oxigraph 0.5.13 has no result-row limit or memory limit. Cloud Run caps the
# rest: one instance, a request timeout, a concurrency limit, and its memory
# limit (a grouping query grew the process past 3 GB in 30 s in the local
# test of 28 Nov 2026; at the limit Cloud Run restarts the instance).
#
# Logs (29 Nov 2026): Cloud Run keeps a request log entry per call, with the
# caller's IP address and the full URL, which for a GET holds the query. Run this
# once, before the first deploy, so the _Default sink stores none of them:
#   gcloud logging sinks update _Default --add-exclusion=name=sparql-request-logs,filter="resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"symbolicworld-sparql\" AND logName=\"projects/$(gcloud config get-value project)/logs/run.googleapis.com%2Frequests\""
# The query count stays readable without them: the service's Metrics tab,
# "Request count" (run.googleapis.com/request_count), kept for 6 weeks.

FROM oxigraph/oxigraph:0.5.13@sha256:260454ee29c091d2cdb99dd156212594ff3127850627adb4cfdcd9b1e425d480 AS load
COPY data/symbolicworld-graph.ttl data/symbolicworld-ontology.ttl data/symbolicworld-void.ttl /import/
RUN ["/usr/local/bin/oxigraph", "load", "--location", "/data", "--file", "/import/symbolicworld-graph.ttl"]
RUN ["/usr/local/bin/oxigraph", "load", "--location", "/data", "--file", "/import/symbolicworld-ontology.ttl", "--graph", "https://symbolicworld.observer/symbolicworld-ontology.ttl"]
RUN ["/usr/local/bin/oxigraph", "load", "--location", "/data", "--file", "/import/symbolicworld-void.ttl", "--graph", "https://symbolicworld.observer/symbolicworld-void.ttl"]
RUN ["/usr/local/bin/oxigraph", "optimize", "--location", "/data"]

FROM oxigraph/oxigraph:0.5.13@sha256:260454ee29c091d2cdb99dd156212594ff3127850627adb4cfdcd9b1e425d480
COPY --from=load /data /data
EXPOSE 8080
CMD ["serve-read-only", "--location", "/data", "--bind", "0.0.0.0:8080", "--cors", "--timeout-s", "30"]
