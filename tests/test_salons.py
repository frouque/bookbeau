from conftest import bearer

CUT = {"name": "Haircut", "durationMinutes": 45, "price": "35.00"}
PHOTO = "https://cdn.example.com/photos/balayage.jpg"
OWNER = {"email": "new@owner.com", "password": "a-password", "displayName": "New"}
SALON = {"name": "Glow Studio", "timezone": "America/Toronto", "depositPercent": 20, "owner": OWNER}


def test_registering_a_salon_creates_its_owner(client):
    resp = client.post("/salons", json=SALON)
    assert resp.status_code == 201
    body = resp.json()
    salon = body["salon"]
    assert salon == {
        "id": salon["id"],
        "name": "Glow Studio",
        "timezone": "America/Toronto",
        "depositPercent": 20,
    }
    assert body["user"]["role"] == "owner"
    assert body["user"]["salonId"] == salon["id"]
    assert body["tokenType"] == "bearer"
    assert "password" not in str(body).lower()

    assert client.get(f"/salons/{salon['id']}").json() == salon
    assert client.get("/salons/999").status_code == 404

    # The returned token works on a protected route.
    resp = client.post("/services", json=CUT, headers=bearer(body["accessToken"]))
    assert resp.status_code == 201


def test_deposit_defaults_to_zero(client):
    body = {k: v for k, v in SALON.items() if k != "depositPercent"}
    assert client.post("/salons", json=body).json()["salon"]["depositPercent"] == 0


def test_invalid_salon_is_rejected(client):
    for bad in (
        {**SALON, "timezone": "Mars/Olympus_Mons"},
        {**SALON, "depositPercent": 101},
        {**SALON, "name": ""},
        {**SALON, "owner": {**OWNER, "password": "short"}},
    ):
        resp = client.post("/salons", json=bad)
        assert resp.status_code == 400, bad
        assert resp.json()["error"] == "invalid_request"


def test_owner_email_must_be_unused_and_nothing_is_left_behind(client, owner):
    resp = client.post("/salons", json={**SALON, "owner": {**OWNER, "email": "OWNER@salon.com"}})
    assert resp.status_code == 409
    assert resp.json()["error"] == "email_taken"
    # The salon was not created without its owner.
    assert client.get(f"/salons/{owner['salonId'] + 1}").status_code == 404


def test_lists_only_show_the_salons_own_data(client, owner, stylist, make_salon, make_stylist):
    other_owner = make_salon("other")
    other_stylist = make_stylist("alex", owner=other_owner)
    for o, s in ((owner, stylist), (other_owner, other_stylist)):
        client.post("/services", json=CUT, headers=o["headers"])
        client.post("/media", json={"url": PHOTO}, headers=o["headers"])
        client.post(f"/salons/{o['salonId']}/feedback", json={"rating": 5, "stylistId": s["id"]})

    for o, s in ((owner, stylist), (other_owner, other_stylist)):
        base = f"/salons/{o['salonId']}"
        assert [u["id"] for u in client.get(f"{base}/users").json()] == [o["id"], s["id"]]
        for resource in ("services", "media", "feedback"):
            rows = client.get(f"{base}/{resource}").json()
            assert len(rows) == 1, resource
        assert len(client.get(f"/stylists/{s['id']}/feedback").json()) == 1

    assert client.get("/salons/999/services").status_code == 404


def test_same_service_name_in_two_salons(client, owner, make_salon):
    other_owner = make_salon("other")
    assert client.post("/services", json=CUT, headers=owner["headers"]).status_code == 201
    assert client.post("/services", json=CUT, headers=other_owner["headers"]).status_code == 201


def test_owner_cannot_touch_another_salons_rows(client, owner, stylist, make_salon):
    other_owner = make_salon("other")
    service = client.post("/services", json=CUT, headers=owner["headers"]).json()
    media = client.post("/media", json={"url": PHOTO}, headers=owner["headers"]).json()
    feedback = client.post(f"/salons/{owner['salonId']}/feedback", json={"rating": 5}).json()
    intruder = other_owner["headers"]

    # Rows of another salon look like they do not exist.
    assert client.put(f"/services/{service['id']}", json=CUT, headers=intruder).status_code == 404
    assert client.delete(f"/services/{service['id']}", headers=intruder).status_code == 404
    assert client.put(f"/media/{media['id']}", json={"url": PHOTO}, headers=intruder).status_code == 404
    assert client.delete(f"/media/{media['id']}", headers=intruder).status_code == 404
    assert client.put(f"/feedback/{feedback['id']}", json={"rating": 1}, headers=intruder).status_code == 404
    assert client.delete(f"/feedback/{feedback['id']}", headers=intruder).status_code == 404

    # Stylist accounts are public, so changing another salon's stylist is forbidden.
    url = f"/stylists/{stylist['id']}"
    assert client.put(f"{url}/services", json={"serviceIds": []}, headers=intruder).status_code == 403
    assert client.put(f"{url}/working-hours", json=[], headers=intruder).status_code == 403

    # Nor can another salon's stylist be named in a request body.
    resp = client.post("/media", json={"stylistId": stylist["id"], "url": PHOTO}, headers=intruder)
    assert resp.status_code == 400
    resp = client.post(
        f"/salons/{other_owner['salonId']}/feedback", json={"rating": 5, "stylistId": stylist["id"]}
    )
    assert resp.status_code == 400

    # Nothing changed.
    assert client.get(f"/salons/{owner['salonId']}/services").json() == [service]


def test_stylist_cannot_offer_another_salons_service(client, stylist, make_salon):
    other_owner = make_salon("other")
    foreign = client.post("/services", json=CUT, headers=other_owner["headers"]).json()
    resp = client.put(
        f"/stylists/{stylist['id']}/services",
        json={"serviceIds": [foreign["id"]]},
        headers=stylist["headers"],
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "invalid_request"


def test_each_owner_adds_stylists_to_their_own_salon(client, owner, make_salon, make_stylist):
    other_owner = make_salon("other")
    mine = make_stylist("sam")
    theirs = make_stylist("alex", owner=other_owner)
    assert mine["salonId"] == owner["salonId"]
    assert theirs["salonId"] == other_owner["salonId"]


def test_owner_updates_own_salon(client, owner, stylist, make_salon):
    url = f"/salons/{owner['salonId']}"
    update = {"name": "Renamed", "timezone": "America/Vancouver", "depositPercent": 25}
    resp = client.put(url, json=update, headers=owner["headers"])
    assert resp.status_code == 200
    assert resp.json() == {"id": owner["salonId"], **update}
    assert client.get(url).json() == resp.json()

    assert client.put(url, json=update).status_code == 401
    assert client.put(url, json=update, headers=stylist["headers"]).status_code == 403
    assert client.put(url, json=update, headers=make_salon("other")["headers"]).status_code == 403
    assert client.put("/salons/999", json=update, headers=owner["headers"]).status_code == 404
    resp = client.put(url, json={**update, "timezone": "Nowhere"}, headers=owner["headers"])
    assert resp.status_code == 400
