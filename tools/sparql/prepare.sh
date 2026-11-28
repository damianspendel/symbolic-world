#!/bin/bash
# Copy the three RDF export files into tools/sparql/data/ for the image.
# Usage: tools/sparql/prepare.sh [DIR]   (DIR defaults to exports/rdf)
# Only these three names are copied. The quotations file is never among them.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"
src="${1:-$root/exports/rdf}"
mkdir -p "$here/data"
rm -f "$here/data/"*
for f in symbolicworld-graph.ttl symbolicworld-ontology.ttl symbolicworld-void.ttl; do
  cp "$src/$f" "$here/data/$f"
  cmp -s "$src/$f" "$here/data/$f" || { echo "copy of $f differs from $src/$f" >&2; exit 1; }
done
(cd "$here/data" && shasum -a 256 symbolicworld-*.ttl | tee SHA256SUMS)
head -3 "$here/data/symbolicworld-graph.ttl" | tail -2
