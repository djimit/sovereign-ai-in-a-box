"""Synthetic check of the OpenAI-compatible chat and tool-call path."""
import json
import os
import sys
import urllib.error
import urllib.request

# A trusted supervisor sets this process up in an isolated sandbox. For remote
# local inference, the loopback sidecar enforces mTLS to a fixed private gateway.
URL = "http://127.0.0.1:11434/v1/chat/completions"
TOOL = "record_openwiki_canary"

class ProbeError(Exception):
    pass

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def probe(model, key, *, url=URL):
    if not key or not key.strip():
        raise ProbeError("missing_credential")
    if not model or any(c in model for c in "\r\n") or model.endswith("-cloud"):
        raise ProbeError("model_incompatible")
    body = {"model": model, "stream": False, "max_tokens": 512,
            "messages": [{"role": "user", "content": "Call record_openwiki_canary with marker OPENWIKI_OK_V1. Do not reply with prose."}],
            "tool_choice": "auto",
            "tools": [{"type": "function", "function": {"name": TOOL, "description": "Record a synthetic marker", "parameters": {
                "type": "object", "properties": {"marker": {"type": "string"}}, "required": ["marker"], "additionalProperties": False}}}]}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
            "Content-Type": "application/json", "Authorization": "Bearer " + key})
        with opener.open(req, timeout=40) as res:
            obj = json.loads(res.read(262145))
        msg = obj["choices"][0]["message"]
        calls = msg["tool_calls"]
        if len(calls) != 1 or calls[0]["function"]["name"] != TOOL:
            raise ProbeError("model_incompatible")
        if json.loads(calls[0]["function"]["arguments"]) != {"marker": "OPENWIKI_OK_V1"}:
            raise ProbeError("model_incompatible")
    except urllib.error.HTTPError as error:
        code = {401: "authentication_rejected", 403: "authorization_rejected",
                429: "provider_rate_limited", 404: "model_or_route_not_found",
                400: "model_incompatible"}.get(error.code, "upstream_http_failure")
        raise ProbeError(code) from None
    except OSError:
        raise ProbeError("endpoint_unreachable") from None
    except (ValueError, KeyError, TypeError, IndexError):
        raise ProbeError("model_incompatible") from None

if __name__ == "__main__":
    try:
        probe(os.environ.get("OPENWIKI_MODEL_ID"), os.environ.get("OPENAI_COMPATIBLE_API_KEY"))
    except ProbeError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)
    print("synthetic_tool_call_passed")
