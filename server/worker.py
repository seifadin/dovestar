"""The Cloudflare Worker's entry: hands each request to protocol.py and sends its answer back. It keeps nothing: no
storage is bound (wrangler.jsonc), and no request's content is logged."""
import protocol
from js import Object
from pyodide.ffi import to_js
from workers import Response, WorkerEntrypoint


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        path = "/" + request.url.split("://", 1)[-1].partition("/")[2].partition("?")[0]
        headers = {name: request.headers.get(name) for name in
                   ("origin", "content-length", "mcp-protocol-version", "mcp-method", "mcp-name")}
        headers = {name: value for name, value in headers.items() if value is not None}
        found = protocol.before_body(request.method, path, headers)
        if found is None:
            # One count for every caller: Claude's own servers call for all its users, so an address says nothing.
            allowed = await self.env.LIMITER.limit(to_js({"key": "all"}, dict_converter=Object.fromEntries))
            found = protocol.handle(headers, await request.text()) if allowed.success else protocol.too_many()
        status, sent, text = found
        return Response(text or None, status=status, headers=sent)
