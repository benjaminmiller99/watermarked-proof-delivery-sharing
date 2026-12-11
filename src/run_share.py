"""Runnable local entry point for the shipment sharing workflow."""

import argparse
import json
import os

from shipment_documents import ProofOfDelivery, ShipmentEvent, encode_pdf, load_client, share_proof


def main() -> None:
    parser = argparse.ArgumentParser(description="Share a watermarked proof of delivery")
    parser.add_argument("--shipment", required=True)
    parser.add_argument("--recipient", required=True)
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--status", default="delivered", choices=["delivered", "exception", "in_transit"])
    parser.add_argument("--bucket", default=os.environ.get("INFRAI_BUCKET", "shipment-documents"))
    args = parser.parse_args()
    client = load_client()
    event = ShipmentEvent(args.shipment, args.status, args.recipient)
    proof = ProofOfDelivery(os.path.basename(args.pdf), encode_pdf(args.pdf))
    shared = share_proof(event, proof, client, args.bucket)
    print(json.dumps(shared.__dict__, indent=2))


if __name__ == "__main__":
    main()
