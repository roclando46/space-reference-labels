(() => {
  const settings = window.labelsAuth || {};
  const authPage = document.body.dataset.authPage;
  const loginPage = authPage === "login";
  const signUpPage = authPage === "signup";
  const authEntryPage = loginPage || signUpPage;
  const status = document.getElementById("authStatus");
  let handoffPending = false;

  const setStatus = (message, isError = false) => {
    if (!status) return;
    status.textContent = message;
    status.classList.toggle("auth-status-error", isError);
  };

  const loginUrl = () => `/login?next=${encodeURIComponent(
    `${window.location.pathname}${window.location.search}${window.location.hash}`
  )}`;

  const establishSession = async () => {
    if (!window.Clerk || !Clerk.session || handoffPending) return false;
    handoffPending = true;
    try {
      const token = await Clerk.session.getToken();
      if (!token) throw new Error("Your sign-in expired. Please sign in again.");
      const response = await fetch("/auth/session", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Authorization": `Bearer ${token}`,
          "Content-Type": "application/json"
        },
        body: "{}"
      });
      const result = await response.json().catch(() => ({}));
      if (response.status === 403) {
        await Clerk.signOut();
        throw new Error(result.error || "Access requires an approved, verified @nhs.net account. Contact the app administrator.");
      }
      if (!response.ok) throw new Error(result.error || "Sign-in could not be verified. Try again.");
      if (loginPage) {
        window.location.replace(settings.next || "/");
      }
      return true;
    } catch (error) {
      if (authEntryPage) setStatus(error.message || "Sign-in could not be verified. Try again.", true);
      else window.location.replace(loginUrl());
      return false;
    } finally {
      handoffPending = false;
    }
  };

  const start = async () => {
    if (!window.Clerk) {
      setStatus("The sign-in service did not load. Check your connection and reload.", true);
      return;
    }
    try {
      if (authEntryPage && !window.__internal_ClerkUICtor) {
        setStatus("The sign-in form did not load. Check your connection and reload.", true);
        return;
      }
      await Clerk.load({
        ...(settings.proxyUrl ? { proxyUrl: settings.proxyUrl } : {}),
        ...(authEntryPage ? { ui: { ClerkUI: window.__internal_ClerkUICtor } } : {}),
        signInUrl: settings.signInUrl,
        signUpUrl: settings.signUpUrl
      });
    } catch (_) {
      setStatus("The sign-in service is temporarily unavailable. Reload to try again.", true);
      return;
    }

    if (authEntryPage) {
      if (Clerk.session) {
        const signedIn = await establishSession();
        if (signedIn) return;
      }
      if (signUpPage) Clerk.mountSignUp(document.getElementById("clerkSignIn"));
      else Clerk.mountSignIn(document.getElementById("clerkSignIn"));
      Clerk.addListener(({ session }) => {
        if (session) establishSession();
      });
      return;
    }

    if (!Clerk.session) {
      window.location.replace(loginUrl());
      return;
    }
    if (!await establishSession()) return;

    window.dispatchEvent(new Event("trust-auth-ready"));
    if (document.body.dataset.authPage === "app") {
      const appScript = document.createElement("script");
      appScript.src = settings.appScriptUrl;
      appScript.defer = true;
      document.body.appendChild(appScript);
    }

    window.setInterval(() => {
      if (Clerk.session) establishSession();
      else window.location.replace(loginUrl());
    }, 30000);

    const signOutButton = document.getElementById("btnSignOut");
    if (signOutButton) {
      signOutButton.addEventListener("click", async () => {
        signOutButton.disabled = true;
        try {
          await Clerk.signOut();
          await fetch("/auth/logout", {
            method: "POST",
            credentials: "same-origin",
            headers: { "Content-Type": "application/json" },
            body: "{}"
          });
        } finally {
          window.location.replace("/login");
        }
      });
    }
  };

  window.addEventListener("load", start, { once: true });
})();
