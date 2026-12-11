import pytest

from src.shipment_documents import ShipmentEvent, should_watermark


def test_exception_with_recipient_is_ready_for_external_sharing():
    event = ShipmentEvent("SHP-42", "exception", "claims@example.com")
    assert should_watermark(event) is True


def test_in_transit_event_stays_internal():
    event = ShipmentEvent("SHP-42", "in_transit", "claims@example.com")
    assert should_watermark(event) is False


def test_delivery_without_recipient_is_not_shareable():
    event = ShipmentEvent("SHP-42", "delivered", "")
    assert should_watermark(event) is False


def test_inline_watermark_is_uploaded_before_download_is_presigned(monkeypatch):
    import base64
    from unittest.mock import MagicMock
    from src import shipment_documents as documents

    client = documents.InfraiClient("test-key")
    pdf = b"%PDF-watermarked-output"
    calls = []

    def request(method, path, body):
        calls.append(body)
        if path == "/v1/pdf/watermark":
            return {"url": "data:application/pdf;base64," + base64.b64encode(pdf).decode()}
        if body["op"] == "put":
            return {"url": "https://storage.example/upload", "headers": None}
        assert upload.called
        return {"url": "https://storage.example/download"}

    upload = MagicMock()
    monkeypatch.setattr(client, "_request", request)
    monkeypatch.setattr(documents, "urlopen", upload)
    result = documents.share_proof(
        documents.ShipmentEvent("SHP-42", "delivered", "claims@example.com"),
        documents.ProofOfDelivery("proof.pdf", "source"), client, "bucket",
    )
    sent = upload.call_args.args[0]
    assert sent.method == "PUT"
    assert sent.data == pdf
    assert calls[1]["content_type"] == "application/pdf"
    assert calls[2]["op"] == "get"
    assert result.download_url == "https://storage.example/download"
