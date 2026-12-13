"""google-genai's own client, through reflexer: `genai.Client(**config)` becomes `reflexer.gemini.Client(**config, reflexer_key=key)`.

Public names alone. The transport also goes by itself: `genai.Client(http_options={"httpx_client": reflexer.gemini.http_client(key)})`.
A served answer's model and id are at `model_version` and `response_id`; reflexer's price, at `sdk_http_response.headers`.
"""
import inspect, os
from google import genai
from . import BASE, Reflexer, installed, supported
from .transport import Both, Through, closed_unless_its_loop_ended, setup_http_client
from .wires import GENERATE

supported("google-genai", [2, 3])
LIBRARIES = {}  # the HTTP libraries installed, either of which google-genai can use
try:
    import httpx
    LIBRARIES["httpx"] = httpx
except ImportError:
    pass
try:
    import httpx2
    LIBRARIES["httpx2"] = httpx2
except ImportError:
    pass
RELEASE = [int(part) for part in installed("google-genai").split(".")[:2]]
DEFAULTS = {"follow_redirects": True} | ({"timeout": None} if RELEASE >= [2, 9] else {})  # what google-genai gives its HTTP clients


def libraries(given):
    """The HTTP library of each thing of one in `given`, the client's own HTTP clients and arguments."""
    return [name for each in given for kind in type(each).__mro__ for name in LIBRARIES if kind.__module__.split(".")[0] == name]


def library(*given):
    """The HTTP library google-genai would use. From 2.33, the one its environment variable names; from 3.0, else that of
    the first thing of either in `given`; else its default, httpx2 from 3.0."""
    named = ["httpx2" if RELEASE >= [3, 0] else "httpx", *LIBRARIES]
    if RELEASE >= [3, 0]:
        named = libraries(given) + named
    if RELEASE >= [2, 33]:
        named = [os.environ.get("GOOGLE_GENAI_HTTP_CLIENT", "").lower().strip()] + named
    return LIBRARIES[next(name for name in named if name in LIBRARIES)]


def trusted(of):
    """The certificates google-genai trusts: SSL_CERT_FILE's and SSL_CERT_DIR's together, and, on httpx (before 3.0, on
    either) with no file named, certifi's."""
    of = of if RELEASE >= [3, 0] else LIBRARIES.get("httpx", of)
    context = of.create_ssl_context(trust_env=bool(os.environ.get("SSL_CERT_FILE")) or of is LIBRARIES.get("httpx2"))
    if os.environ.get("SSL_CERT_DIR"):
        context.load_verify_locations(capath=os.environ["SSL_CERT_DIR"])
    return context


def own_client(of, kind, given=None, arguments=None):
    """The HTTP client it would have built, by what it takes: `client_args` may hold what only aiohttp takes,
    whose `ssl` is an async one's `verify`. Its defaults are google-genai's."""
    arguments = arguments or {}
    taken = {name: value for name, value in arguments.items() if name in inspect.signature(kind).parameters} | ({"verify": arguments["ssl"]} if "ssl" in arguments and kind is of.AsyncClient else {})
    return given or kind(**DEFAULTS | ({} if "verify" in taken else {"verify": trusted(of)}) | taken)


http_client       = setup_http_client(lambda: own_client(library(), library().Client),      GENERATE)
async_http_client = setup_http_client(lambda: own_client(library(), library().AsyncClient), GENERATE)


ABOVE = ("event_hooks", "auth", "params", "headers", "cookies", "timeout", "follow_redirects", "max_redirects", "base_url")  # what the outer client acts on


def library_of(request):
    return next(each for each in LIBRARIES.values() if isinstance(request, each.Request))


def client_args(key, own=None, base=BASE, sample=1.0, namespace=None, answer=True, store=True, pass_through=False, timeout_ms=None):
    """What to give as both `client_args` and `async_client_args`, for what builds its own `genai.Client` and takes only
    those. `own`, the client's own: split as `setup_http_client`
    splits a client, so its hooks run once, above, and never see our key. A transport given also keeps the SDK off aiohttp.
    `limits`, which an HTTP client given a transport does not read, tells google-genai the library `own` is of, hidden in ours."""
    own, one = own or {}, Reflexer(key, GENERATE, base, sample, namespace=namespace, answer=answer, store=store, pass_through=pass_through, timeout_ms=timeout_ms)
    below = {name: value for name, value in own.items() if name not in ABOVE}
    above = {name: value for name, value in own.items() if name in ABOVE}
    of_own = {"limits": LIBRARIES[name].Limits() for name in libraries(own.values())[:1]}
    return DEFAULTS | of_own | above | {
        "transport": Both(library_of, lambda of: Through(one, own_client(of, of.Client, None, below)), lambda of: Through(one, own_client(of, of.AsyncClient, None, below)))}


class Client(genai.Client):
    def __init__(self, *, reflexer_key, reflexer_base=BASE, sample=1.0, reflexer_namespace=None, reflexer_answer=True, reflexer_store=True,
                 reflexer_pass_through=False, reflexer_timeout_ms=None, http_options=None, **config):
        options = genai.types.HttpOptions.model_validate(http_options or {})
        way = dict(base=reflexer_base, sample=sample, namespace=reflexer_namespace, answer=reflexer_answer,
                 store=reflexer_store, pass_through=reflexer_pass_through, timeout_ms=reflexer_timeout_ms)
        sync, unsync = options.client_args or {}, options.async_client_args or {}
        of = library(options.httpx_client, options.httpx_async_client, *sync.values(), *unsync.values())
        verify = {name: value for name, value in (sync or unsync).items() if name == "verify"}  # given for one kind, google-genai takes it for both
        self.reflexer_http = http_client(reflexer_key, own_client(of, of.Client, options.httpx_client, verify | sync), **way)
        self.reflexer_built = options.httpx_client is None
        self.reflexer_async_built = options.httpx_async_client is None
        self.reflexer_async_http = async_http_client(reflexer_key, options.httpx_async_client, **way) if options.httpx_async_client is not None \
            else of.AsyncClient(**client_args(reflexer_key, verify | unsync, **way))  # one for each event loop, as stock's own
        super().__init__(http_options=options.model_copy(update={
            "httpx_client": self.reflexer_http, "httpx_async_client": self.reflexer_async_http,
        }), **config)
        self.aio.aclose = self.closing_async(self.aio.aclose)

    def closing_async(self, aclose):
        async def closing():
            await aclose()
            if self.reflexer_async_built:
                await closed_unless_its_loop_ended(self.reflexer_async_http)

        return closing

    def close(self):
        """It closes only what it built, and it was handed ours; a client's own stays the client's."""
        super().close()
        if self.reflexer_built:
            self.reflexer_http.close()
