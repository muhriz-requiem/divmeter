"""Proves urllib follows a cross-host redirect, so the allowlist check in
HttpClient.get() runs only after the request has already reached the target."""

import urllib.request

handler = urllib.request.HTTPRedirectHandler()
req = urllib.request.Request("https://data.sec.gov/x", headers={"User-Agent": "ua a@b.c"})

for code, newurl in [
    (302, "https://evil.example/steal"),
    (301, "http://evil.example/plain"),
    (307, "https://169.254.169.254/latest/meta-data/"),
]:
    followed = handler.redirect_request(req, None, code, "Found", {}, newurl)
    print(code, "->", followed.full_url if followed else None,
          "| headers kept:", dict(followed.header_items()) if followed else None)
