# Security

Run the proxy on a trusted machine and keep it bound to `127.0.0.1`. The
Bearer token selects a configuration. It does not authenticate local
clients independently. Other processes with loopback access can list
configuration IDs and names and can submit requests via the configured COSMA
account. Avoid exposing this port through a tunnel, reverse proxy, or
forwarding rule.

Keep the local configuration, Hermes provider settings, real configuration
IDs, and diagnostic files out of version control. The proxy sends the COSMA
user key only on its fixed HTTPS API requests and rejects redirects.
Diagnostics report status and request sizes without including keys, headers,
prompts, or raw response bodies. Review any material before sharing it.

Leave tool emulation disabled unless needed. When enabled, use a narrow
allowlist and review Hermes's permissions for the tools that it can execute.
