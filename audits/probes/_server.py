"""Tiny scripted HTTP server used by the audit probes.

Not part of the package or the test suite. Each probe starts one on
127.0.0.1 and records every request (method, path, headers, body) so the
auditor can see exactly what the client put on the wire.
"""

from __future__ import annotations

import json
import os
import ssl
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable

_CERT: dict[str, str] | None = None


def _cert_paths() -> tuple[str, str]:
    """Generate a self-signed cert for 127.0.0.1 once per process."""
    global _CERT
    if _CERT is not None:
        return _CERT["cert"], _CERT["key"]
    import datetime as dt
    import ipaddress

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(dt.datetime.utcnow() - dt.timedelta(days=1))
        .not_valid_after(dt.datetime.utcnow() + dt.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    folder = Path(tempfile.mkdtemp(prefix="cf-tls-"))
    cert_path, key_path = folder / "cert.pem", folder / "key.pem"
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    _CERT = {"cert": str(cert_path), "key": str(key_path)}
    return _CERT["cert"], _CERT["key"]


def trust_local_cert() -> None:
    """Make urllib's default context trust the probe CA via SSL_CERT_FILE."""
    cert, _ = _cert_paths()
    os.environ["SSL_CERT_FILE"] = cert


class ScriptedServer:
    def __init__(
        self,
        handler: Callable[[BaseHTTPRequestHandler, dict], None],
        *,
        tls: bool = False,
        port: int = 0,
        host: str = "127.0.0.1",
    ) -> None:
        self.requests: list[dict] = []
        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args: object) -> None:  # silence
                pass

            def _record(self) -> dict:
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n) if n else b""
                rec = {
                    "method": self.command,
                    "path": self.path,
                    "headers": {k.lower(): v for k, v in self.headers.items()},
                    "body": body,
                }
                outer.requests.append(rec)
                return rec

            def do_POST(self) -> None:
                handler(self, self._record())

            def do_GET(self) -> None:
                handler(self, self._record())

        self.httpd = ThreadingHTTPServer((host, port), H)
        scheme = "http"
        if tls:
            cert, key = _cert_paths()
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(cert, key)
            self.httpd.socket = ctx.wrap_socket(self.httpd.socket, server_side=True)
            scheme = "https"
        self.scheme = scheme
        bound = self.httpd.server_address[1]
        suffix = "" if bound == 443 else f":{bound}"
        self.url = f"{scheme}://{host}{suffix}"
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self) -> "ScriptedServer":
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


def send_json(h: BaseHTTPRequestHandler, obj: object, status: int = 200) -> None:
    body = json.dumps(obj).encode()
    h.send_response(status)
    h.send_header("Content-Type", "application/json")
    h.send_header("Content-Length", str(len(body)))
    h.send_header("Connection", "close")
    h.end_headers()
    h.wfile.write(body)


def send_raw(h: BaseHTTPRequestHandler, body: bytes, status: int = 200) -> None:
    h.send_response(status)
    h.send_header("Content-Type", "application/json")
    h.send_header("Content-Length", str(len(body)))
    h.send_header("Connection", "close")
    h.end_headers()
    h.wfile.write(body)


def chat_ok(text: str = "ok") -> dict:
    return {
        "id": "chatcmpl-probe",
        "model": "probe-model",
        "choices": [{"message": {"role": "assistant", "content": text}}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1},
    }
