def _post(client, salon_id, **fields):
    resp = client.post(f"/salons/{salon_id}/feedback", json={"rating": 5, **fields})
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_anyone_can_leave_feedback(client, stylist):
    salon_id = stylist["salonId"]
    salon = _post(client, salon_id, comment="Lovely place")
    about_stylist = _post(client, salon_id, stylistId=stylist["id"], authorName="Jane", rating=4)
    assert salon["stylistId"] is None
    assert salon["authorName"] is None
    assert about_stylist["stylistId"] == stylist["id"]

    assert len(client.get(f"/salons/{salon_id}/feedback").json()) == 2
    stylist_feedback = client.get(f"/stylists/{stylist['id']}/feedback").json()
    assert [f["id"] for f in stylist_feedback] == [about_stylist["id"]]


def test_invalid_feedback(client, owner):
    url = f"/salons/{owner['salonId']}/feedback"
    assert client.post(url, json={"rating": 6}).status_code == 400
    assert client.post(url, json={"rating": 0}).status_code == 400
    assert client.post("/salons/999/feedback", json={"rating": 3}).status_code == 404
    resp = client.post(url, json={"rating": 3, "stylistId": 999})
    assert resp.status_code == 400
    assert resp.json()["error"] == "invalid_request"


def test_stylist_moderates_own_feedback_only(client, owner, stylist, make_stylist):
    other = make_stylist("alex")
    mine = _post(client, owner["salonId"], stylistId=stylist["id"])
    theirs = _post(client, owner["salonId"], stylistId=other["id"])
    salon = _post(client, owner["salonId"])
    update = {"rating": 3, "comment": "edited"}

    resp = client.put(f"/feedback/{mine['id']}", json=update, headers=stylist["headers"])
    assert resp.status_code == 200
    assert resp.json()["comment"] == "edited"
    assert resp.json()["stylistId"] == stylist["id"]

    for target in (theirs, salon):
        assert client.put(f"/feedback/{target['id']}", json=update, headers=stylist["headers"]).status_code == 403
        assert client.delete(f"/feedback/{target['id']}", headers=stylist["headers"]).status_code == 403

    assert client.delete(f"/feedback/{mine['id']}", headers=stylist["headers"]).status_code == 204


def test_owner_moderates_all_feedback(client, owner, stylist):
    about_stylist = _post(client, owner["salonId"], stylistId=stylist["id"])
    salon = _post(client, owner["salonId"])
    for target in (about_stylist, salon):
        assert client.delete(f"/feedback/{target['id']}", headers=owner["headers"]).status_code == 204
    assert client.get(f"/salons/{owner['salonId']}/feedback").json() == []


def test_moderation_needs_login(client, owner):
    fb = _post(client, owner["salonId"])
    assert client.put(f"/feedback/{fb['id']}", json={"rating": 1}).status_code == 401
    assert client.delete(f"/feedback/{fb['id']}").status_code == 401
    assert client.delete("/feedback/999", headers=owner["headers"]).status_code == 404
