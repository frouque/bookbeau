import pytest

from bookbeau.core.errors import ForbiddenError
from bookbeau.db.session import SessionLocal
from bookbeau.models.user import User
from bookbeau.schemas.salon import SalonIn
from bookbeau.schemas.service import ServiceIn
from bookbeau.schemas.user import UserCreate
from bookbeau.services import services as service_service
from bookbeau.services.salons import update_salon
from bookbeau.services.users import signup
from bookbeau.services.working_hours import set_working_hours

CUT = {"name": "Haircut", "description": "Wash and cut", "durationMinutes": 45, "price": "35.50"}
NAILS = {"name": "Manicure", "durationMinutes": 30, "price": "25"}


def _create(client, owner, data):
    resp = client.post("/services", json=data, headers=owner["headers"])
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_owner_manages_catalog(client, owner):
    created = _create(client, owner, CUT)
    assert created["price"] == "35.50"
    assert created["durationMinutes"] == 45

    resp = client.put(
        f"/services/{created['id']}", json={**CUT, "price": "40.00"}, headers=owner["headers"]
    )
    assert resp.status_code == 200
    assert resp.json()["price"] == "40.00"

    assert client.get(f"/salons/{owner['salonId']}/services").json()[0]["price"] == "40.00"

    resp = client.delete(f"/services/{created['id']}", headers=owner["headers"])
    assert resp.status_code == 204
    assert client.get(f"/salons/{owner['salonId']}/services").json() == []


def test_price_keeps_exact_decimal_value(client, owner):
    created = _create(client, owner, {**NAILS, "price": "19.99"})
    assert created["price"] == "19.99"


def test_price_is_returned_as_stored(client, owner):
    created = _create(client, owner, {**NAILS, "price": "25"})
    assert created["price"] == "25.00"
    resp = client.put(f"/services/{created['id']}", json={**NAILS, "price": "30.5"}, headers=owner["headers"])
    assert resp.json()["price"] == "30.50"
    assert client.get(f"/salons/{owner['salonId']}/services").json()[0]["price"] == "30.50"


def test_invalid_service_is_rejected(client, owner):
    for bad in (
        {**CUT, "price": "-1"},
        {**CUT, "price": "10.999"},
        {**CUT, "price": "100000000"},
        {**CUT, "durationMinutes": 0},
        {**CUT, "name": ""},
    ):
        resp = client.post("/services", json=bad, headers=owner["headers"])
        assert resp.status_code == 400, bad


def test_duplicate_service_name(client, owner):
    _create(client, owner, CUT)
    resp = client.post("/services", json=CUT, headers=owner["headers"])
    assert resp.status_code == 409


def test_update_to_duplicate_service_name_is_rejected(client, owner):
    _create(client, owner, CUT)
    manicure = _create(client, owner, NAILS)

    resp = client.put(
        f"/services/{manicure['id']}",
        json={**NAILS, "name": CUT["name"]},
        headers=owner["headers"],
    )

    assert resp.status_code == 409
    assert resp.json()["error"] == "service_exists"
    assert [service["name"] for service in client.get(f"/salons/{owner['salonId']}/services").json()] == ["Haircut", "Manicure"]


def test_catalog_changes_need_owner(client, owner, stylist):
    assert client.post("/services", json=CUT).status_code == 401
    assert client.post("/services", json=CUT, headers=stylist["headers"]).status_code == 403
    service = _create(client, owner, CUT)
    assert client.put(f"/services/{service['id']}", json=CUT, headers=stylist["headers"]).status_code == 403
    assert client.delete(f"/services/{service['id']}", headers=stylist["headers"]).status_code == 403


def test_missing_service_is_404(client, owner):
    assert client.put("/services/999", json=CUT, headers=owner["headers"]).status_code == 404
    assert client.delete("/services/999", headers=owner["headers"]).status_code == 404


def test_stylist_sets_own_services(client, owner, stylist):
    cut = _create(client, owner, CUT)
    nails = _create(client, owner, NAILS)
    url = f"/stylists/{stylist['id']}/services"

    resp = client.put(url, json={"serviceIds": [cut["id"], nails["id"]]}, headers=stylist["headers"])
    assert resp.status_code == 200
    assert [s["name"] for s in resp.json()] == ["Haircut", "Manicure"]

    # Replacing the list drops services not in it.
    client.put(url, json={"serviceIds": [nails["id"]]}, headers=stylist["headers"])
    assert [s["name"] for s in client.get(url).json()] == ["Manicure"]


def test_stylist_cannot_set_other_stylists_services(client, owner, stylist, make_stylist):
    cut = _create(client, owner, CUT)
    other = make_stylist("alex")
    resp = client.put(
        f"/stylists/{other['id']}/services", json={"serviceIds": [cut["id"]]}, headers=stylist["headers"]
    )
    assert resp.status_code == 403

    resp = client.put(
        f"/stylists/{other['id']}/services", json={"serviceIds": [cut["id"]]}, headers=owner["headers"]
    )
    assert resp.status_code == 200


def test_unknown_service_id_in_list(client, stylist):
    resp = client.put(
        f"/stylists/{stylist['id']}/services", json={"serviceIds": [999]}, headers=stylist["headers"]
    )
    assert resp.status_code == 400
    assert resp.json()["error"] == "invalid_request"


def test_deleting_service_removes_it_from_stylist_lists(client, owner, stylist):
    cut = _create(client, owner, CUT)
    url = f"/stylists/{stylist['id']}/services"
    client.put(url, json={"serviceIds": [cut["id"]]}, headers=stylist["headers"])
    client.delete(f"/services/{cut['id']}", headers=owner["headers"])
    assert client.get(url).json() == []


def test_unknown_stylist_is_404(client, owner):
    assert client.get("/stylists/999/services").status_code == 404
    resp = client.put("/stylists/999/services", json={"serviceIds": []}, headers=owner["headers"])
    assert resp.status_code == 404


def test_permissions_hold_in_the_service_layer(client, owner, stylist, make_stylist):
    """Not only at the door: the services refuse a stylist whoever calls them."""
    colleague_id = make_stylist("alex")["id"]
    data = ServiceIn(name="Haircut", duration_minutes=45, price="40")
    salon = SalonIn(name="Mine now", timezone="America/Toronto")
    account = UserCreate(email="new@salon.com", password="long-password", display_name="New")
    service_id = client.post("/services", json=CUT, headers=owner["headers"]).json()["id"]
    with SessionLocal() as db:
        user = db.get(User, stylist["id"])
        for call in (
            lambda: service_service.create_service(db, user, data),
            lambda: service_service.update_service(db, user, service_id, data),
            lambda: service_service.delete_service(db, user, service_id),
            lambda: update_salon(db, user, user.salon_id, salon),
            lambda: signup(db, account, user),
            lambda: service_service.set_stylist_services(db, user, colleague_id, [service_id]),
            lambda: set_working_hours(db, user, colleague_id, []),
        ):
            with pytest.raises(ForbiddenError):
                call()
