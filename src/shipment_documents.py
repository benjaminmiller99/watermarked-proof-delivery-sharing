"""Watermark a proof-of-delivery document before external sharing."""

from dataclasses import dataclass
import base64
import json
import os
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


INFRAI_BASE_URL = "https://api.infrai.cc"
WATERMARK_CAPABILITY = "infrai.pdf.watermark"


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"Infrai request rejected: {code}")
        self.code = code
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class ShipmentEvent:
    shipment_id: str
    status: str
    recipient: str


@dataclass(frozen=True)
class ProofOfDelivery:
    filename: str
    pdf_base64: str


@dataclass(frozen=True)
class SharedDocument:
    shipment_id: str
    filename: str
    download_url: str


class InfraiClient:
    def __init__(self, api_key: str, base_url: str = INFRAI_BASE_URL):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    def _request(self, method: str, path: str, body: dict[str, Any]) -> dict[str, Any]:
        payload = json.dumps(body).encode("utf-8")
        for attempt in range(3):
            request = Request(
                self.base_url + path,
                data=payload,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                method=method,
            )
            try:
                with urlopen(request, timeout=30) as response:
                    status = response.status
                    raw = response.read()
            except HTTPError as error:
                status = error.code
                raw = error.read()
                if status == 429 and attempt < 2:
                    retry_after = error.headers.get("Retry-After")
                    delay = float(retry_after) if retry_after else 2**attempt
                    time.sleep(delay)
                    continue
                if status >= 500:
                    raise RuntimeError(f"Infrai transport failure: HTTP {status}") from error
            except URLError as error:
                raise RuntimeError("Infrai transport failure") from error

            envelope = json.loads(raw.decode("utf-8"))
            if not envelope.get("ok"):
                error = envelope.get("error", {})
                raise InfraiError(error.get("code", "REQUEST_REJECTED"), error, status)
            return envelope.get("data", {})
        raise RuntimeError("Infrai request retry limit reached")

    def watermark(self, pdf_base64: str, label: str, bucket: str, key: str) -> dict[str, Any]:
        result = self._request(
            "POST",
            "/v1/pdf/watermark",
            {
                "pdf": pdf_base64,
                "text": label,
                "opacity": 0.35,
                "position": "center",
            },
        )
        prefix = "data:application/pdf;base64,"
        output_url = result.get("url", "")
        if not output_url.startswith(prefix):
            raise ValueError("watermark did not return an inline PDF")
        pdf = base64.b64decode(output_url[len(prefix):], validate=True)
        upload = self._request(
            "POST",
            f"/v1/storage/object/presign/{bucket}/{key}",
            {"op": "put", "content_type": "application/pdf"},
        )
        headers = dict(upload.get("headers") or {})
        headers["Content-Type"] = "application/pdf"
        request = Request(upload["url"], data=pdf, headers=headers, method="PUT")
        with urlopen(request, timeout=30) as response:
            response.read()
        return result

    def presign_download(self, bucket: str, key: str) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/v1/storage/object/presign/{bucket}/{key}",
            {"op": "get", "expires_seconds": 3600, "response_disposition": "attachment"},
        )


def should_watermark(event: ShipmentEvent) -> bool:
    return event.status in {"delivered", "exception"} and bool(event.recipient)


def share_proof(event: ShipmentEvent, proof: ProofOfDelivery, client: InfraiClient, bucket: str) -> SharedDocument:
    if not should_watermark(event):
        raise ValueError("proof is not ready for external sharing")
    label = f"Shipment {event.shipment_id} | Shared with {event.recipient}"
    document_key = f"shipments/{event.shipment_id}/{proof.filename}"
    client.watermark(proof.pdf_base64, label, bucket, document_key)
    result = client.presign_download(bucket, document_key)
    download_url = result.get("url", "")
    if not download_url:
        raise ValueError("watermarked document did not include a download URL")
    return SharedDocument(event.shipment_id, proof.filename, download_url)


def load_client() -> InfraiClient:
    api_key = os.environ["INFRAI_API_KEY"]
    return InfraiClient(api_key)


def encode_pdf(path: str) -> str:
    with open(path, "rb") as handle:
        return base64.b64encode(handle.read()).decode("ascii")
