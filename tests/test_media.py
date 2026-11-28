PHOTO = "https://cdn.example.com/photos/balayage.jpg"


def test_stylist_posts_own_media(client, stylist):
    resp = client.post(
        "/media", json={"stylistId": stylist["id"], "url": PHOTO, "caption": "Balayage"},
        headers=stylist["headers"],
    )
    assert resp.status_code == 201
    post = resp.json()
    assert post["url"] == PHOTO

    assert [m["id"] for m in client.get(f"/stylists/{stylist['id']}/media").json()] == [post["id"]]

    resp = client.put(
        f"/media/{post['id']}", json={"url": PHOTO, "caption": "New caption"}, headers=stylist["headers"]
    )
    assert resp.status_code == 200
    assert resp.json()["caption"] == "New caption"

    assert client.delete(f"/media/{post['id']}", headers=stylist["headers"]).status_code == 204
    assert client.get(f"/salons/{stylist['salonId']}/media").json() == []


def test_stylist_cannot_post_for_others_or_salon(client, stylist, make_stylist):
    other = make_stylist("alex")
    for body in ({"stylistId": other["id"], "url": PHOTO}, {"url": PHOTO}):
        assert client.post("/media", json=body, headers=stylist["headers"]).status_code == 403


def test_owner_manages_salon_and_stylist_media(client, owner, stylist):
    resp = client.post("/media", json={"url": PHOTO}, headers=owner["headers"])
    assert resp.status_code == 201
    assert resp.json()["stylistId"] is None

    stylist_post = client.post(
        "/media", json={"stylistId": stylist["id"], "url": PHOTO}, headers=stylist["headers"]
    ).json()
    assert client.delete(f"/media/{stylist_post['id']}", headers=owner["headers"]).status_code == 204


def test_stylist_cannot_edit_others_media(client, owner, stylist):
    salon_post = client.post("/media", json={"url": PHOTO}, headers=owner["headers"]).json()
    resp = client.put(f"/media/{salon_post['id']}", json={"url": PHOTO}, headers=stylist["headers"])
    assert resp.status_code == 403
    assert client.delete(f"/media/{salon_post['id']}", headers=stylist["headers"]).status_code == 403


def test_invalid_media(client, owner):
    assert client.post("/media", json={"url": "not a url"}, headers=owner["headers"]).status_code == 400
    assert client.post("/media", json={"url": PHOTO}).status_code == 401
    resp = client.post("/media", json={"stylistId": 999, "url": PHOTO}, headers=owner["headers"])
    assert resp.status_code == 400
    assert client.put("/media/999", json={"url": PHOTO}, headers=owner["headers"]).status_code == 404
