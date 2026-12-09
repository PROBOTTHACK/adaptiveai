"""Certificate PDF (reportlab). Certificates themselves are issued by the engine (branching.issue_certificates)."""
import logging
from io import BytesIO
from urllib.parse import quote, urlsplit

from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas

from app import config
from app.engine import graph
from app.models import Certificate

log = logging.getLogger(__name__)


def public_base(raw: str | None = None) -> str:
    """Normalised PUBLIC_BASE_URL (scheme://host[:port][/path], no trailing slash), or '' when unset/invalid."""
    raw = (config.PUBLIC_BASE_URL if raw is None else raw).strip().rstrip("/")
    if not raw:
        return ""
    parts = urlsplit(raw)
    if parts.scheme not in ("http", "https") or not parts.netloc or parts.query or parts.fragment:
        log.warning("PUBLIC_BASE_URL ignored: expected an http(s) origin")
        return ""
    return raw


def verify_url(public_id: str, base: str | None = None) -> str:
    """Absolute verification link when PUBLIC_BASE_URL is set, else the relative path (local development)."""
    return f"{public_base(base)}/verify/{quote(public_id, safe='')}"


def render_pdf(cert: Certificate, holder: str) -> bytes:
    """One-page landscape certificate with the public verification id."""
    buf = BytesIO()
    w, h = landscape(A4)
    c = canvas.Canvas(buf, pagesize=(w, h))
    c.setLineWidth(3)
    c.rect(30, 30, w - 60, h - 60)
    c.setFont("Helvetica-Bold", 34)
    c.drawCentredString(w / 2, h - 130, "Certificate of Mastery")
    c.setFont("Helvetica", 16)
    c.drawCentredString(w / 2, h - 190, "This certifies that")
    c.setFont("Helvetica-Bold", 28)
    c.drawCentredString(w / 2, h - 235, holder)
    c.setFont("Helvetica", 16)
    c.drawCentredString(w / 2, h - 280, "has mastered every concept of")
    c.setFont("Helvetica-Bold", 22)
    c.drawCentredString(w / 2, h - 315, (cert.title or graph.clusters().get(cert.cluster_id, {}).get("name") or cert.cluster_id))
    c.setFont("Helvetica", 12)
    c.drawCentredString(w / 2, 110, f"Issued {cert.issued_at:%Y-%m-%d} by AdaptiveAI Lite")
    c.drawCentredString(w / 2, 90, f"Verify at {verify_url(cert.public_id)}")
    c.showPage()
    c.save()
    return buf.getvalue()
