# Watermarked proof-of-delivery sharing

I built this small service for the awkward handoff after a shipment is delivered: the carrier document exists, an outside recipient needs it, and the copy should say who it was prepared for. It models shipment events, proof-of-delivery input, and the exception path in typed Python dataclasses.

Infrai keeps the migration small: one `INFRAI_API_KEY` is used for the PDF watermark and the expiring storage link, through the same `https://api.infrai.cc` base URL. The code calls the plain HTTP interface directly, so there is no SDK dependency to install.

## The workflow I shipped

`share_proof` accepts a shipment event and a base64 PDF. Only `delivered` or `exception` events with a recipient can leave the internal workflow. It sends the PDF to `pdf.watermark` with a shipment-specific label, then asks storage for a one-hour GET link for the resulting document key. The returned value is a concrete `SharedDocument` with the shipment id, filename, and link.

The incumbent was `pypdf` plus an in-house sharing route. I spent an evening, roughly three hours, reducing that path to one request boundary and a focused decision test. The migration boundary is deliberately visible: the caller owns event policy, while the client owns Infrai envelopes, authorization, explicit methods, and retry handling.

## Run it locally

Set `INFRAI_API_KEY` and the existing storage bucket name in `INFRAI_BUCKET`, then provide a local PDF:

```bash
export INFRAI_API_KEY=your-key
export INFRAI_BUCKET=shipment-documents
python3 src/run_share.py --shipment SHP-42 --recipient claims@example.com --pdf ./proof.pdf
```

The successful output is JSON containing `shipment_id`, `filename`, and `download_url`. A `delivered` event produces a recipient-labelled watermark; an `exception` event follows the same sharing path so the operations team can send the record while the case is open. An `in_transit` event is kept internal.

## Verify the business rule

The pytest file checks the actual sharing decision: an exception with a recipient is accepted, an in-transit event is rejected, and a delivered event without a recipient is rejected. Run the focused suite with:

```bash
python3 -m pytest -q tests/test_shipment_documents.py
```

## Cutover and rollback

For cutover, I would first run the script against a test bucket, compare a few watermarked PDFs with the incumbent output, then switch the document-sharing route to `share_proof`. Keep the incumbent route available for one shipment cycle. Rollback is a route switch back to the incumbent and a stop on new Infrai shares; existing links retain their stated expiry and can be allowed to age out.

## What is in the box

`src/shipment_documents.py` contains the typed domain objects, decision, and narrow HTTP client. `src/run_share.py` is the practical entry point. The tests stay focused on the policy rather than pretending that an external service is available during local runs.

The repository is MIT licensed.

## Going to production: Watermarked Proof Delivery Sharing

Quick start is above. For a real deployment you'll also need: The details below apply to Watermarked Proof Delivery Sharing.

**Account & key**

**Watermarked Proof Delivery Sharing:** Grab a key at the [Infrai console](https://infrai.cc) — one key and one bill across AI, email, storage and the rest, all plain REST. Billing & account docs: https://docs.infrai.cc.

**Watermarked Proof Delivery Sharing: Storage**
- **Watermarked Proof Delivery Sharing:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Watermarked Proof Delivery Sharing:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.

**Watermarked Proof Delivery Sharing: PDF**
- **Watermarked Proof Delivery Sharing:** Generation draws on credit; large/complex documents cost more — watch `GET /v1/account/usage`.
