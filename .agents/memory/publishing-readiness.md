---
name: Publishing readiness
description: External hosting constraints behind the authentication-aware publishing checks.
---

Replit's publishing startup probe checks `/` and expects HTTP 200. Keep an anonymous-safe response there without allowing anonymous access to label data.

**Why:** Publishing failed even though the server launched: the production authentication origin was absent, so the root request returned 503. A redirect-only anonymous root also does not meet the documented startup requirement.

**How to apply:** Check production origin configuration against the URL returned by the deployment service, not the development preview URL. Do not bypass authentication or return success for missing authentication configuration just to pass a probe.
