import http.client
import io
import json
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import cosma_proxy as proxy


USER_KEY = "fixture-user-key"
CONFIG_ID = "fixture-configuration"
PROMPT = "Synthetic conversation"
TOOL = {
    "type": "function",
    "function": {
        "name": "get_current_time",
        "parameters": {
            "type": "object",
            "properties": {"timezone": {"type": "string"}},
            "required": ["timezone"],
        },
    },
}


class UpstreamResponse(io.BytesIO):
    status = 200

    def __init__(self, data):
        super().__init__(json.dumps(data).encode())


class ProxyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = proxy.ThreadingHTTPServer(("127.0.0.1", 0), proxy.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def setUp(self):
        for name, value in {
            "API_KEY": USER_KEY,
            "ENABLED": True,
            "ALLOWED": {"get_current_time"},
            "_discovered": [],
            "_discovered_at": 0.0,
            "_last_attempt": -1000.0,
        }.items():
            self.start_patch(patch.object(proxy, name, value))
        self.upstream = self.start_patch(patch.object(proxy.COSMA_HTTP, "open"))

    def start_patch(self, patcher):
        result = patcher.start()
        self.addCleanup(patcher.stop)
        return result

    def request(self, method, path, body=None, token=None):
        headers = {"Content-Type": "application/json"} if body is not None else {}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        client = http.client.HTTPConnection(*self.server.server_address, timeout=3)
        try:
            client.request(method, path, None if body is None else json.dumps(body), headers)
            response = client.getresponse()
            return response.status, response.getheader("Content-Type"), response.read().decode()
        finally:
            client.close()

    def chat(self, token=CONFIG_ID, **options):
        request = {"model": "cosma", "messages": [{"role": "user", "content": PROMPT}]}
        request.update(options)
        return self.request("POST", "/v1/chat/completions", request, token)

    def test_health_and_unknown_endpoint(self):
        status, _, body = self.request("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["proxy_version"], "8")
        self.assertEqual(self.request("GET", "/unknown")[0], 404)
        self.upstream.assert_not_called()

    def test_model_discovery_and_cache_expiry(self):
        self.upstream.side_effect = [
            UpstreamResponse({"value": [{"id": CONFIG_ID, "name": "Example automation"}]}),
            TimeoutError(),
            TimeoutError(),
        ]
        for when, path, expected in [
            (1000, "/v1/models", ["cosma", CONFIG_ID]),
            (1030, "/models", ["cosma", CONFIG_ID]),
            (1061, "/v1/models", ["cosma", CONFIG_ID]),
            (1601, "/v1/models", ["cosma"]),
        ]:
            with self.subTest(when=when), patch.object(proxy.time, "monotonic", return_value=when):
                status, _, body = self.request("GET", path)
                self.assertEqual(status, 200)
                self.assertEqual([model["id"] for model in json.loads(body)["data"]], expected)
        self.assertEqual(self.upstream.call_count, 3)
        request = self.upstream.call_args_list[0].args[0]
        self.assertEqual(request.full_url, proxy.DISCOVERY_URL)
        self.assertEqual(request.get_header("X-api-key"), USER_KEY)
        self.assertEqual(self.upstream.call_args_list[0].kwargs["timeout"], 5)

    def test_model_discovery_falls_back_without_prior_success(self):
        self.upstream.return_value = UpstreamResponse({"unexpected": []})
        status, _, body = self.request("GET", "/v1/models")
        self.assertEqual(status, 200)
        self.assertEqual([model["id"] for model in json.loads(body)["data"]], ["cosma"])

    def test_chat_uses_separate_routing_and_user_credentials(self):
        self.upstream.return_value = UpstreamResponse({"status": "completed", "text": "OK"})
        with self.assertLogs("cosma_proxy", "INFO") as logs:
            status, _, body = self.chat(model=CONFIG_ID)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["choices"][0]["message"]["content"], "OK")
        request = self.upstream.call_args.args[0]
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.full_url, proxy.URL)
        self.assertEqual(request.get_header("X-api-key"), USER_KEY)
        self.assertEqual(json.loads(request.data), {
            "configurationId": CONFIG_ID, "text": f"USER:\n{PROMPT}"
        })
        for private_value in (USER_KEY, CONFIG_ID, PROMPT):
            self.assertNotIn(private_value, "\n".join(logs.output))

    def test_chat_rejects_missing_bearer_and_mismatched_model(self):
        self.assertEqual(self.chat(token=None)[0], 401)
        self.assertEqual(self.chat(model="another-configuration")[0], 400)
        self.upstream.assert_not_called()

    def test_streaming_has_finish_reason_usage_and_done(self):
        self.upstream.return_value = UpstreamResponse({"status": "completed", "text": "OK"})
        status, content_type, body = self.chat(stream=True, stream_options={"include_usage": True})
        self.assertEqual(status, 200)
        self.assertTrue(content_type.startswith("text/event-stream"))
        events = [line.removeprefix("data: ") for line in body.splitlines() if line]
        self.assertEqual(events.pop(), "[DONE]")
        role, text, finish, usage = map(json.loads, events)
        self.assertEqual(role["choices"][0]["delta"], {"role": "assistant"})
        self.assertEqual(text["choices"][0]["delta"], {"content": "OK"})
        self.assertEqual(finish["choices"][0]["finish_reason"], "stop")
        self.assertEqual(usage["usage"]["total_tokens"], 0)

    def test_tool_call_is_validated_and_returned_to_hermes(self):
        args = {"timezone": "UTC"}
        response = {"tool_call": {"name": "get_current_time", "arguments": args}}
        self.upstream.return_value = UpstreamResponse({"status": "completed", "text": json.dumps(response)})
        status, _, body = self.chat(tools=[TOOL], tool_choice="required")
        self.assertEqual(status, 200)
        choice = json.loads(body)["choices"][0]
        self.assertEqual(choice["finish_reason"], "tool_calls")
        call = choice["message"]["tool_calls"][0]["function"]
        self.assertEqual(call["name"], "get_current_time")
        self.assertEqual(json.loads(call["arguments"]), args)

    def test_invalid_tool_arguments_return_bad_gateway(self):
        response = {"tool_call": {"name": "get_current_time", "arguments": {"timezone": 123}}}
        self.upstream.return_value = UpstreamResponse({"status": "completed", "text": json.dumps(response)})
        self.assertEqual(self.chat(tools=[TOOL])[0], 502)

    def test_upstream_error_bodies_are_kept_private(self):
        self.upstream.side_effect = HTTPError(
            proxy.URL, 401, "Unauthorized", {}, UpstreamResponse({"message": USER_KEY})
        )
        with self.assertLogs("cosma_proxy", "INFO") as logs:
            status, _, body = self.chat()
        self.assertEqual(status, 401)
        self.assertNotIn(USER_KEY, body)
        self.assertNotIn(USER_KEY, "\n".join(logs.output))

    def test_redirect_handler_returns_an_http_error(self):
        from urllib.request import ProxyHandler, Request, build_opener

        paths = []

        def redirect(handler):
            paths.append(handler.path)
            if handler.path == "/start":
                handler.send_response(302)
                handler.send_header("Location", "/redirect-target")
                handler.end_headers()
            else:
                handler.send_error(404)

        host, port = self.server.server_address
        request = Request(f"http://{host}:{port}/start", headers={"x-api-key": USER_KEY})
        opener = build_opener(ProxyHandler({}), proxy.NoRedirects())
        with patch.object(proxy.Handler, "do_GET", redirect):
            with self.assertRaises(HTTPError) as error:
                opener.open(request, timeout=3)
            with error.exception:
                self.assertEqual(error.exception.code, 302)
        self.assertEqual(paths, ["/start"])


if __name__ == "__main__":
    unittest.main()
