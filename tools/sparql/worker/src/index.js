// Forwards a request to the SPARQL service and returns its answer unchanged.
// It passes on the method, the path and query string, the body, and only the
// headers a SPARQL request and its CORS preflight need. Nothing else of the
// caller's request, the address included, is sent on.
const PASSED = ['accept', 'content-type', 'origin',
  'access-control-request-method', 'access-control-request-headers']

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
    return new Response(answer.body, { status: answer.status, statusText: answer.statusText, headers: answer.headers })
  }
}
