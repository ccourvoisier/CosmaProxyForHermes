# Changelog

## V8

- Separate COSMA user authentication from the configuration ID supplied by Hermes.
- Discover configurations through the COSMA API with a last-successful cache and a local alias.
- Preserve JSON and SSE chat responses and optional, allowlisted tool emulation.
- Reject upstream redirects and limit diagnostic fields to avoid leaking sensitive data.
- Add a generic Windows proxy launcher, a sample configuration, and offline regression tests.
