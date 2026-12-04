# COSMA Proxy for Hermes

A local, text-only adapter between Hermes Agent's OpenAI-compatible client and the COSMA Automation API. Each COSMA automation configuration can appear as a model in the proxy's model list.

```mermaid
flowchart LR
    H["Hermes Agent"] -->|"OpenAI chat request + configuration ID as Bearer token"| P["Local proxy"]
    P -->|"HTTPS chat request with configurationId and text"| C["COSMA Automation API"]
    P -->|"HTTPS configuration discovery"| C
    J["Local cosma_config.json"] -->|"User API key sent upstream as x-api-key"| P
```

## Requirements

- Python 3.10 or later, Git, and Hermes Agent.
- A COSMA user API key and a COSMA automation configuration that the account can run.

## Install and start

Clone the repository and enter its folder.

```sh
git clone https://github.com/ccourvoisier/CosmaProxyForHermes.git
cd CosmaProxyForHermes
```

Create a local environment and copy the example configuration.

**Windows PowerShell**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item cosma_config.example.json cosma_config.json
```

**macOS or Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp cosma_config.example.json cosma_config.json
chmod 600 cosma_config.json
```

Replace the placeholder in the local `cosma_config.json` with your **COSMA user API key**. Keep the file local. Start the proxy with `start_hermes.bat` on Windows or `.venv/bin/python cosma_proxy.py` on macOS and Linux. Leave it running while using Hermes.

## Configure Hermes

In Hermes Agent, run `hermes model` and select the custom endpoint. In a Hermes client with provider settings, use the same fields.

| Setting | Value |
| --- | --- |
| API base URL | `http://127.0.0.1:8000/v1` |
| API Key | The **COSMA configuration ID** for the automation you want to run |
| Model ID | `cosma` or the same configuration ID entered in API Key |

Run Hermes on the same host as the proxy. The proxy uses the Bearer value as the upstream `configurationId`, and the user API key from the local JSON as the upstream `x-api-key`. When choosing a different discovered model, update the API Key field to match it.

[Hermes custom provider documentation](https://hermes-agent.nousresearch.com/docs/integrations/providers) · [COSMA Automation API documentation](https://cosma.app/docs/automations/api)

## Check the connection

```sh
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8000/v1/models
```

Use `curl.exe` in Windows PowerShell. Health should report `proxy_version` as `8`. The model list includes the local `cosma` alias and any discovered configurations. Discovery uses a five-second timeout and attempts a refresh at most once per minute. If a refresh fails, the last successful in-memory list is available for up to ten minutes from that success. With no valid cache, the proxy returns only `cosma`. A known configuration ID can still be entered manually.

## Chat, streaming, and tools

The proxy flattens text messages into a single prompt. For clients requesting Server-Sent Events, it waits for COSMA to return the complete response, then emits OpenAI-style events and `[DONE]`. Usage counters are placeholders. COSMA runs requiring an interactive step return an error.

Tool emulation is opt-in. Set `enable_tool_calling` to `true` and populate `allowed_tools` with the exact names of tools you trust Hermes to run. The proxy requests a structured tool call from COSMA, validates the arguments against the tool schema, and returns it to Hermes for execution. Tool schemas with references are unsupported. The proxy never runs tools itself.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Connection refused | Confirm the proxy is running and Hermes uses the loopback base URL above. |
| Only `cosma` appears | Inspect the local discovery status and verify the COSMA user API key and account configurations. |
| Local `401` | Check that Hermes sends the configuration ID in its API Key field. |
| `COSMA HTTP 401` | Check the COSMA user API key in the local JSON. |
| Model mismatch (`400`) | Set Model ID to `cosma` or make it match the value in Hermes API Key. |
| `COSMA HTTP 404` | Verify that the configured automation exists and belongs to the account authenticated by the user key. |

The proxy writes rotating diagnostics to `cosma_proxy.log` beside the script. Keep the proxy on loopback and see [SECURITY.md](SECURITY.md) before sharing any diagnostic output.

## Tests

With dependencies installed, run `python -m unittest discover -s tests -v` using the virtual environment's Python. Tests use synthetic data, a local HTTP server and simulated COSMA responses. No COSMA account is needed.
