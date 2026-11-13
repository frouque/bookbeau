WEEK = [
    {"weekday": 0, "startTime": "13:00", "endTime": "17:00"},
    {"weekday": 0, "startTime": "09:00", "endTime": "12:00"},
    {"weekday": 2, "startTime": "10:00", "endTime": "18:00"},
]


def test_stylist_sets_and_reads_working_hours(client, stylist):
    url = f"/stylists/{stylist['id']}/working-hours"
    resp = client.put(url, json=WEEK, headers=stylist["headers"])
    assert resp.status_code == 200

    hours = client.get(url).json()
    assert hours == [
        {"weekday": 0, "startTime": "09:00:00", "endTime": "12:00:00"},
        {"weekday": 0, "startTime": "13:00:00", "endTime": "17:00:00"},
        {"weekday": 2, "startTime": "10:00:00", "endTime": "18:00:00"},
    ]

    # PUT replaces the whole schedule.
    client.put(url, json=WEEK[2:], headers=stylist["headers"])
    assert len(client.get(url).json()) == 1


def test_overlapping_blocks_are_rejected(client, stylist):
    resp = client.put(
        f"/stylists/{stylist['id']}/working-hours",
        json=[
            {"weekday": 1, "startTime": "09:00", "endTime": "13:00"},
            {"weekday": 1, "startTime": "12:00", "endTime": "15:00"},
        ],
        headers=stylist["headers"],
    )
    assert resp.status_code == 400


def test_invalid_blocks_are_rejected(client, stylist):
    url = f"/stylists/{stylist['id']}/working-hours"
    for bad in (
        {"weekday": 7, "startTime": "09:00", "endTime": "10:00"},
        {"weekday": 1, "startTime": "10:00", "endTime": "09:00"},
        {"weekday": 1, "startTime": "10:00", "endTime": "10:00"},
    ):
        assert client.put(url, json=[bad], headers=stylist["headers"]).status_code == 400, bad


def test_only_self_or_owner_can_set_hours(client, owner, stylist, make_stylist):
    other = make_stylist("alex")
    url = f"/stylists/{other['id']}/working-hours"
    assert client.put(url, json=WEEK, headers=stylist["headers"]).status_code == 403
    assert client.put(url, json=WEEK).status_code == 401
    assert client.put(url, json=WEEK, headers=owner["headers"]).status_code == 200
