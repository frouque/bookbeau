def _post(client, **fields):
    resp = client.post("/feedback", json={"rating": 5, **fields})
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_anyone_can_leave_feedback(client, stylist):
    salon = _post(client, comment="Lovely place")
    about_stylist = _post(client, stylistId=stylist["id"], authorName="Jane", rating=4)
    assert salon["stylistId"] is None
    assert salon["authorName"] is None
    assert about_stylist["stylistId"] == stylist["id"]

    assert len(client.get("/feedback").json()) == 2
    stylist_feedback = client.get(f"/stylists/{stylist['id']}/feedback").json()
    assert [f["id"] for f in stylist_feedback] == [about_stylist["id"]]


def test_invalid_feedback(client, owner):
    assert client.post("/feedback", json={"rating": 6}).status_code == 400
    assert client.post("/feedback", json={"rating": 0}).status_code == 400
    resp = client.post("/feedback", json={"rating": 3, "stylistId": 999})
    assert resp.status_code == 400
    assert resp.json()["error"] == "invalid_request"


def test_stylist_moderates_own_feedback_only(client, owner, stylist, make_stylist):
    other = make_stylist("alex")
    mine = _post(client, stylistId=stylist["id"])
    theirs = _post(client, stylistId=other["id"])
    salon = _post(client)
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
    about_stylist = _post(client, stylistId=stylist["id"])
    salon = _post(client)
    for target in (about_stylist, salon):
        assert client.delete(f"/feedback/{target['id']}", headers=owner["headers"]).status_code == 204
    assert client.get("/feedback").json() == []


def test_moderation_needs_login(client, owner):
    fb = _post(client)
    assert client.put(f"/feedback/{fb['id']}", json={"rating": 1}).status_code == 401
    assert client.delete(f"/feedback/{fb['id']}").status_code == 401
    assert client.delete("/feedback/999", headers=owner["headers"]).status_code == 404
