// The "checked by" wording, Damian 2026-11-26: a claim names the
// model that checked it by FAMILY, never by the recorded id. The records carry
// verified_by = "claude-fable-5" for every reference, while the gate's model
// version changed during mining (Fable 5, then Fable 5.1 in pipeline/state.json); the id
// names the family only, so the page says so: "a Claude Fable 5 model".
// Shared by web/build-atlas.mjs (the static pages) and web/src/main.js (the app).
export function checkerFamily(id) {
  const m = /^claude-([a-z]+)-(\d+)\b/.exec(String(id || ''))
  return m ? `Claude ${m[1][0].toUpperCase()}${m[1].slice(1)} ${m[2]}` : null
}

export function checkerName(id) {
  const f = checkerFamily(id)
  return f ? `a ${f} model` : null
}
