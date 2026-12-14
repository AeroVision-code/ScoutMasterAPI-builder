"""The scenes methods send the right requests, and refuse a decision the API would
refuse before any request is made.

Run with:  pytest tests
"""
import pytest

from scoutmasterapi_builder.api import ScoutMasterAPI


class _FakeResponse:
    status_code = 200
    ok = True
    text = ""
    content = b"{}"

    def json(self):
        return {"data": {}}


@pytest.fixture
def sent():
    """The (HTTP method, endpoint, query params, JSON body) of every request made."""
    api = ScoutMasterAPI(verbose=False, output_format="json")
    api.access_token, api._token_expiry = "token", float("inf")
    calls = []

    def fake_request(method, endpoint, **kwargs):
        calls.append((method, endpoint, kwargs.get("params"), kwargs.get("json")))
        return _FakeResponse()

    api._request = fake_request
    return api, calls


def test_scenes_filters(sent):
    api, calls = sent
    api.scenes("F", layer_source_id="S", status=["pending", "unchecked"], start="2026-01-01", limit=50)
    method, endpoint, params, _ = calls[0]
    assert method == "GET" and endpoint.endswith("fields/F/scenes")
    assert params == {"layer_source_id": "S", "status": ["pending", "unchecked"],
                      "start": "2026-01-01", "limit": 50}


def test_scenes_single_status_becomes_list(sent):
    api, calls = sent
    api.scenes("F", status="rejected", limit=1)
    assert calls[0][2]["status"] == ["rejected"]


def test_scenes_unknown_status(sent):
    api, calls = sent
    with pytest.raises(ValueError):
        api.scenes("F", status="hidden")
    assert calls == []


def test_scene_reject(sent):
    api, calls = sent
    api.scene_reject(12, "duplicate", note="10:38 was picked")
    method, endpoint, _, body = calls[0]
    assert method == "PUT" and endpoint.endswith("scenes/12/quality")
    assert body == {"status": "rejected", "reason": "duplicate", "note": "10:38 was picked"}


def test_scene_approve_sends_no_reason(sent):
    api, calls = sent
    api.scene_approve(12)
    assert calls[0][3] == {"status": "approved"}


def test_rejection_needs_a_reason(sent):
    api, calls = sent
    with pytest.raises(ValueError):
        api.scene_decide(12, "rejected")
    with pytest.raises(ValueError):
        api.scene_decide(12, "pending")
    assert calls == []


def test_field_scenes_decide(sent):
    api, calls = sent
    api.field_scenes_decide("F", [
        {"layer_stack_id": 1, "status": "approved"},
        {"layer_stack_id": "2", "status": "rejected", "reason": "duplicate"},
    ])
    method, endpoint, _, body = calls[0]
    assert method == "PUT" and endpoint.endswith("fields/F/scenes/quality")
    assert body == {"decisions": [
        {"layer_stack_id": 1, "status": "approved"},
        {"layer_stack_id": 2, "status": "rejected", "reason": "duplicate"},
    ]}


def test_field_scenes_decide_checks_every_decision(sent):
    api, calls = sent
    with pytest.raises(ValueError):
        api.field_scenes_decide("F", [{"layer_stack_id": 1, "status": "rejected"}])
    with pytest.raises(ValueError):
        api.field_scenes_decide("F", [{"status": "approved"}])
    with pytest.raises(ValueError):
        api.field_scenes_decide("F", [])
    assert calls == []


def test_provider_filtered_sync(sent):
    api, calls = sent
    api.scenes_provider_filtered_sync("F")
    api.scenes_provider_filtered_sync("F", active_only=True)
    assert [(m, e.split("/v3/")[-1]) for m, e, _p, _b in calls] == [
        ("POST", "fields/F/scenes/provider-filtered/sync"),
        ("POST", "fields/F/scenes/provider-filtered/sync?active_only=true"),
    ]
