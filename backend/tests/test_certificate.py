"""Certificate verification URLs (PUBLIC_BASE_URL) in the PDF and the API."""
from datetime import datetime

import pytest
from reportlab.pdfgen import canvas

from app import config
from app.models import Certificate
from app.services import certificate
from tests.conftest import api_goal, pass_item


@pytest.mark.parametrize("raw, expected", [
    ("", "/verify/abc123"),                                            # unset -> relative (local dev)
    ("   ", "/verify/abc123"),
    ("https://learn.example.org", "https://learn.example.org/verify/abc123"),
    ("https://learn.example.org/", "https://learn.example.org/verify/abc123"),  # trailing slash ignored
    ("http://localhost:5173", "http://localhost:5173/verify/abc123"),
    ("https://example.org/academy/", "https://example.org/academy/verify/abc123"),
    ("learn.example.org", "/verify/abc123"),                           # no scheme -> ignored
    ("javascript:alert(1)", "/verify/abc123"),                         # not http(s) -> ignored
    ("https://example.org/?next=x", "/verify/abc123"),                 # query -> ignored
])
def test_verify_url(raw, expected):
    assert certificate.verify_url("abc123", raw) == expected


def test_public_id_is_url_escaped():
    assert certificate.verify_url("a/b?c", "https://x.org") == "https://x.org/verify/a%2Fb%3Fc"


@pytest.mark.parametrize("base, expected", [("", "Verify at /verify/pid9"),
                                            ("https://learn.example.org/", "Verify at https://learn.example.org/verify/pid9")])
def test_pdf_prints_the_configured_link(monkeypatch, base, expected):
    drawn = []
    real = canvas.Canvas.drawCentredString
    monkeypatch.setattr(canvas.Canvas, "drawCentredString",
                        lambda self, x, y, text, *a, **k: (drawn.append(text), real(self, x, y, text, *a, **k))[1])
    monkeypatch.setattr(config, "PUBLIC_BASE_URL", base)
    cert = Certificate(user_id=1, goal_id=1, cluster_id="react", public_id="pid9", issued_at=datetime(2026, 1, 2))
    pdf = certificate.render_pdf(cert, "Ada")
    assert pdf.startswith(b"%PDF") and expected in drawn


@pytest.mark.parametrize("base, prefix", [("", "/verify/"), ("https://learn.example.org/", "https://learn.example.org/verify/")])
def test_submit_path_and_verify_return_verify_url(monkeypatch, api, base, prefix):
    monkeypatch.setattr(config, "PUBLIC_BASE_URL", base)
    client, _ = api
    h, gid, items = api_goal(client, "frontend", {"html_basics"})
    [cert] = pass_item(client, h, items[0]["id"])["new_certificates"]
    assert cert["verify_url"] == prefix + cert["public_id"]
    assert client.get(f"/goals/{gid}/path", headers=h).json()["certificates"][0]["verify_url"] == cert["verify_url"]
    assert client.get(f"/verify/{cert['public_id']}").json()["verify_url"] == cert["verify_url"]
