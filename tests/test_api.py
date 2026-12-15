import pytest
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db


def login(name="Ali"):
    c = APIClient()
    r = c.post("/api/v1/players/guest/", {"username": name}, format="json")
    assert r.status_code == 201
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['session_token']}")
    return c, r.json()


def test_health(db):
    r = APIClient().get("/api/v1/health/")
    assert r.status_code == 200 and r.json() == {"status": "ok", "db": "connected"}


@pytest.mark.parametrize("name", ["a", "x" * 21, "", "  "])
def test_guest_validation(name):
    r = APIClient().post("/api/v1/players/guest/", {"username": name}, format="json")
    assert r.status_code == 400 and r.json()["error"]["code"] == "validation_error"


def test_auth_required():
    assert APIClient().post("/api/v1/matches/", {}, format="json").status_code in (401, 403)
    c = APIClient()
    c.credentials(HTTP_AUTHORIZATION="Bearer nope")
    assert c.post("/api/v1/matches/", {}, format="json").status_code == 401


def test_pvp_flow_and_no_answer_leak(questions):
    a, pa = login("Ali")
    b, pb = login("Veli")
    m = a.post("/api/v1/matches/", {"mode": "pvp"}, format="json").json()
    assert m["status"] == "waiting" and len(m["room_code"]) == 6

    j = b.post(f"/api/v1/matches/{m['room_code'].lower()}/join/").json()
    assert j["status"] == "in_progress" and j["phase"] == "conquest"
    mid = m["id"]

    starter, sp = (a, pa) if j["current_turn_player_id"] == pa["player_id"] else (b, pb)
    other = b if starter is a else a
    r = starter.post(f"/api/v1/matches/{mid}/turns/start/", {}, format="json").json()
    turn = r["active_turn"]
    assert "correct_option_index" not in str(turn) and "numeric_answer" not in str(turn)
    # rakip de cevabı göremez
    seen = other.get(f"/api/v1/matches/{mid}/state/").json()
    assert seen["active_turn"]["must_answer"] is False
    assert "correct" not in str(seen["active_turn"])

    ans = {"option_index": 0} if turn["question"]["type"] == "multiple_choice" else {"numeric_value": 1}
    r = starter.post(f"/api/v1/matches/{mid}/turns/{turn['id']}/answer/", ans, format="json")
    assert r.status_code == 200
    # ikinci cevap reddedilir
    r2 = starter.post(f"/api/v1/matches/{mid}/turns/{turn['id']}/answer/", ans, format="json")
    assert r2.status_code == 409


def test_state_since_returns_light_response(questions):
    a, _ = login()
    m = a.post("/api/v1/matches/", {"mode": "bot", "difficulty": "easy"}, format="json").json()
    assert m["mode"] == "bot" and m["status"] == "in_progress"
    r = a.get(f"/api/v1/matches/{m['id']}/state/?since={m['version']}").json()
    assert r["changed"] is False
    r = a.get(f"/api/v1/matches/{m['id']}/state/?since=0").json()
    assert r["changed"] is True


def test_outsider_cannot_read_state(questions):
    a, _ = login("Ali")
    c, _ = login("Can")
    m = a.post("/api/v1/matches/", {"mode": "bot"}, format="json").json()
    r = c.get(f"/api/v1/matches/{m['id']}/state/")
    assert r.status_code == 403 and r.json()["error"]["code"] == "not_a_participant"


def test_cannot_join_bot_room(questions):
    a, _ = login("Ali")
    c, _ = login("Can")
    m = a.post("/api/v1/matches/", {"mode": "bot"}, format="json").json()
    assert c.post(f"/api/v1/matches/{m['room_code']}/join/").status_code == 409


def test_leave_and_schema():
    a, p = login()
    m = a.post("/api/v1/matches/", {"mode": "pvp"}, format="json").json()
    r = a.post(f"/api/v1/matches/{m['id']}/leave/").json()
    assert r["status"] == "cancelled"
    assert APIClient().get("/api/schema/").status_code == 200


def test_avatar_selection_and_profile_update(questions):
    c = APIClient()
    r = c.post("/api/v1/players/guest/", {"username": "Ali", "avatar": "sipahi"}, format="json")
    assert r.status_code == 201 and r.json()["avatar"] == "sipahi"
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['session_token']}")
    assert c.get("/api/v1/players/me/").json()["avatar"] == "sipahi"
    r = c.patch("/api/v1/players/me/", {"avatar": "lagimci"}, format="json")
    assert r.status_code == 200 and r.json()["avatar"] == "lagimci" and r.json()["username"] == "Ali"
    assert c.patch("/api/v1/players/me/", {"avatar": "bot"}, format="json").status_code == 400
    assert c.post("/api/v1/players/guest/", {"username": "Veli", "avatar": "x"}, format="json").status_code == 400
    # varsayılan piyon + durumda görünür; bot'un piyonu sabit
    d, _ = login("Can")
    state = d.post("/api/v1/matches/", {"mode": "bot"}, format="json").json()
    avatars = {p["username"]: p["avatar"] for p in state["players"]}
    assert avatars["Can"] == "yeniceri" and avatars["Bot Akritas"] == "bot"
