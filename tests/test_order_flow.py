import hashlib
import hmac
import importlib.util
import json
import pathlib
import urllib.request

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "k8s" / "e2e" / "order_flow.py"
spec = importlib.util.spec_from_file_location("order_flow", SCRIPT)
order_flow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(order_flow)


def test_sign_matches_reference_hmac():
    body = b'{"id":"1","type":"shipment.shipped"}'
    expected = "sha256=" + hmac.new(b"s3cr3t", body, hashlib.sha256).hexdigest()
    assert order_flow.sign("s3cr3t", body) == expected


def test_wait_for_times_out():
    try:
        order_flow.wait_for("never", lambda: None, timeout=0.2, interval=0.05)
    except order_flow.StepFailed as exc:
        assert "never" in str(exc)
    else:
        raise AssertionError("expected StepFailed")


def test_webhook_sink_records_and_finds_deliveries():
    sink = order_flow.WebhookSink(0)
    port = sink.server.server_address[1]
    body = json.dumps({"id": "e1", "type": "shipment.shipped", "data": {"order_id": "o-1"}}).encode()
    req = urllib.request.Request(
        "http://127.0.0.1:%d/hook" % port,
        data=body,
        headers={"X-Parcelry-Event": "shipment.shipped", "X-Parcelry-Signature": order_flow.sign("k", body)},
    )
    with urllib.request.urlopen(req, timeout=5) as resp:
        assert resp.status == 204
    hit = sink.find("shipment.shipped", "o-1")
    assert hit and hit["signature"] == order_flow.sign("k", hit["body"])
    assert sink.find("shipment.shipped", "o-2") is None
    sink.server.shutdown()
