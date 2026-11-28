// Forwards a request to the SPARQL service and returns its answer, with the
// Worker's own host in place of the Cloud Run host in a text answer. It passes on the method, the path and query string, the body, and only the
// headers a SPARQL request and its CORS preflight need. Nothing else of the
// caller's request, the address included, is sent on.
const PASSED = ['accept', 'content-type', 'origin',
  'access-control-request-method', 'access-control-request-headers']
// answers read as text and rewritten; everything else passes through as bytes
const TEXT = /^(text\/|application\/(sparql-results\+(json|xml)|json|ld\+json|xml|rdf\+xml|n-triples|n-quads|trig|turtle|javascript))/i

export default {
  async fetch(request, env) {
    // SPARQL_ORIGIN, a Worker secret, is the Cloud Run address (see wrangler.toml)
    if (!env.SPARQL_ORIGIN) return new Response('The service is not configured.', { status: 503 })
    const url = new URL(request.url)
    const target = new URL(url.pathname + url.search, env.SPARQL_ORIGIN)
    const headers = new Headers({ 'user-agent': 'symbolicworld-sparql-proxy' })
    for (const name of PASSED) {
      const value = request.headers.get(name)
      if (value) headers.set(name, value)
    }
    const init = { method: request.method, headers, redirect: 'manual' }
    if (request.method !== 'GET' && request.method !== 'HEAD') init.body = request.body
    const answer = await fetch(target, init)
    // A text answer (the service description, the editor's page, a result set)
    // can name the Cloud Run host, which names the Google Cloud project: the
    // Worker puts its own host in its place, so the project never leaves here.
    const type = answer.headers.get('content-type') || ''
    if (!TEXT.test(type)) {
      return new Response(answer.body, { status: answer.status, statusText: answer.statusText, headers: answer.headers })
    }
    const originHost = new URL(env.SPARQL_ORIGIN).host
    const body = (await answer.text()).split(originHost).join(url.host)
    const headers2 = new Headers(answer.headers)
    headers2.delete('content-length')
    headers2.delete('content-encoding')
    for (const name of ['location', 'content-location', 'link']) {
      const v = headers2.get(name)
      if (v) headers2.set(name, v.split(originHost).join(url.host))
    }
    return new Response(body, { status: answer.status, statusText: answer.statusText, headers: headers2 })
  }
}
