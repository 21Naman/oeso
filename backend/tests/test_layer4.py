from fastapi.testclient import TestClient

from app import fulfil, openreq, quotes
from app.main import app
from app.store import store

c = TestClient(app)


def setup_function():
    store.reset()


def _accepted(name="Rice cooker", qty=1, price=1500, dlv=60, hh="HH-01"):
    rid = openreq.create(store, hh, {"en": name}, qty, "", "en", "text")["request_id"]
    quotes.quote(store, rid, price, dlv)
    assert quotes.accept(store, rid, hh)["ok"]
    return rid


def _at_village(*rids):
    for r in rids:
        assert fulfil.mark_ordered(store, r)["ok"]
    sid = fulfil.pack(store)["shipment"]
    assert fulfil.receive(store, sid)["ok"]
    return sid


def _req(rid):
    return next(x for x in store.requests if x["id"] == rid)


def test_stages_must_go_in_order():
    rid = _accepted()
    assert not fulfil.receive(store, "SH-001")["ok"] and not fulfil.pack(store)["ok"]
    assert fulfil.mark_ordered(store, rid)["ok"] and not fulfil.mark_ordered(store, rid)["ok"]
    assert not fulfil.handover(store, rid, "0000")["ok"]


def test_one_shipment_carries_every_ordered_parcel():
    a, b = _accepted("Rice cooker"), _accepted("Torch", price=300, dlv=20, hh="HH-02")
    sid = _at_village(a, b)
    assert _req(a)["shipment"] == _req(b)["shipment"] == sid
    assert _req(a)["status"] == _req(b)["status"] == "AT_VILLAGE"
    assert [e["stage"] for e in _req(a)["events"]] == ["ACCEPTED", "ORDERED", "PACKED", "AT_VILLAGE"]


def test_handover_with_the_right_code_pays_city_shop_and_commissions_village_shop():
    rid = _accepted(qty=2, price=1500, dlv=60)  # total 3060, deposit 150, commission 3% of 3000 = 90
    before = store.pay.available("HH-01")
    _at_village(rid)
    otp = _req(rid)["otp"]
    r = fulfil.handover(store, rid, otp)
    assert r["ok"] and r["commission"] == 90 and r["request"]["status"] == "DELIVERED" and "otp" not in r["request"]
    assert store.pay.funds["HH-01"] == 5000 - 3060 and store.pay.hold.get("HH-01", 0) == 0
    assert store.pay.funds["cityshop"] == 3060 - 90 and store.pay.funds["villageshop"] == 90
    assert store.pay.verify()["ok"]


def test_wrong_codes_never_open_the_parcel_and_five_misses_issue_a_new_code():
    rid = _accepted()
    _at_village(rid)
    old = _req(rid)["otp"]
    wrong = "0000" if old != "0000" else "1111"
    for _ in range(4):
        assert fulfil.handover(store, rid, wrong)["code"] == "BAD_OTP"
    assert fulfil.handover(store, rid, wrong)["code"] == "OTP_RESET"
    assert _req(rid)["status"] == "AT_VILLAGE" and store.pay.funds.get("cityshop", 0) == 0


def test_the_pickup_code_is_shown_to_the_villager_only():
    rid = _accepted()
    _at_village(rid)
    s = c.get("/api/state").json()
    assert s["me"]["requests"][0]["otp"] == _req(rid)["otp"]
    assert all("otp" not in x for x in s["requests"])


def test_household_without_the_balance_cannot_take_the_parcel_and_keeps_its_deposit():
    rid = _accepted(price=2000)
    _at_village(rid)
    store.pay.funds["HH-01"] = 100  # less than the unpaid balance after the 100 deposit
    r = fulfil.handover(store, rid, _req(rid)["otp"])
    assert r["code"] == "INSUFFICIENT_FUNDS" and _req(rid)["status"] == "AT_VILLAGE"


def test_no_decline_or_reprice_once_ordered_but_out_of_stock_still_refunds():
    rid = _accepted()
    fulfil.mark_ordered(store, rid)
    assert not quotes.decline(store, rid, "HH-01")["ok"] and not quotes.quote(store, rid, 900)["ok"]
    start = store.pay.available("HH-01")
    assert quotes.unavailable(store, rid)["ok"] and store.pay.available("HH-01") == start + 75


def test_http_flow_end_to_end():
    rid = _accepted()
    assert c.post(f"/api/requests/{rid}/ordered").json()["ok"]
    sid = c.post("/api/shipments/pack").json()["shipment"]
    assert c.post(f"/api/shipments/{sid}/receive").json()["parcels"] == 1
    assert c.post(f"/api/requests/{rid}/handover", json={"otp": "x"}).status_code == 400
    assert c.post(f"/api/requests/{rid}/handover", json={"otp": _req(rid)["otp"]}).json()["code"] == "DELIVERED"
