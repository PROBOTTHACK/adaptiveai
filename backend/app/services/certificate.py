"""Certificate PDF (reportlab). Certificates themselves are issued by the engine (branching.issue_certificates)."""
from io import BytesIO

from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas

from app.engine import graph
from app.models import Certificate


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
    c.drawCentredString(w / 2, h - 315, graph.clusters()[cert.cluster_id]["name"])
    c.setFont("Helvetica", 12)
    c.drawCentredString(w / 2, 110, f"Issued {cert.issued_at:%Y-%m-%d} by AdaptiveAI Lite")
    c.drawCentredString(w / 2, 90, f"Verify at /verify/{cert.public_id}")
    c.showPage()
    c.save()
    return buf.getvalue()
