---
name: Publishing readiness
description: External hosting constraints behind the authentication-aware publishing checks.
---

Replit's publishing startup probe checks `/` and expects HTTP 200. Keep an anonymous-safe response there without allowing anonymous access to label data.

**Why:** Publishing failed even though the server launched: the production authentication origin was absent, so the root request returned 503. A redirect-only anonymous root also does not meet the documented startup requirement.

**How to apply:** Check production origin configuration against the URL returned by the deployment service, not the development preview URL. Do not bypass authentication or return success for missing authentication configuration just to pass a probe.

The Clerk proxy must advertise the approved public HTTPS origin, not assume the application's internal request scheme is the public scheme.

**Why:** On the published VM, an HTTPS browser request produced a Clerk script redirect to HTTP and an environment response of `host_invalid`. TLS termination and internal proxy hops can make the application's request scheme differ from the browser's.

**How to apply:** Keep the proxy URL tied to an explicitly approved public origin matching the request host. Do not fix this by rotating managed Clerk keys, loosening authentication, or trusting arbitrary browser-supplied origin headers.

For the legacy browser SDK, supply the proxy at script bootstrap, not only in the later `Clerk.load` call.

**Why:** The asynchronously loaded SDK can contact its direct Clerk hostname before the app's load handler runs, leaving the form blank or delayed despite healthy proxy endpoints.

**How to apply:** Keep the same server-resolved proxy URL on the SDK script's `data-clerk-proxy-url` attribute and the client load settings across login, main and print pages. Verify browser requests, not just HTTP availability.
