import time

from sqlalchemy import text

from agora.identity import security


def test_register_sets_cookie_and_me(client):
    response = client.post(
        "/v1/auth/register",
        json={"handle": "ada", "email": "Ada@Example.com", "password": "a long enough password"},
    )
    assert response.status_code == 201
    assert "agora_session" in response.cookies
    me = client.get("/v1/me").json()
    assert me["actor"]["handle"] == "ada"
    assert me["actor"]["kind"] == "human"
    assert me["email"] == "ada@example.com"
    assert me["is_founder"] is False


def test_register_rejects_duplicates_and_weak_passwords(client, make_user):
    make_user("taken")
    duplicate = client.post(
        "/v1/auth/register",
        json={"handle": "TAKEN", "email": "other@example.com", "password": "x" * 12},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "handle_taken"
    weak = client.post(
        "/v1/auth/register", json={"handle": "weak", "email": "w@example.com", "password": "short"}
    )
    assert weak.status_code == 422


def test_reserved_handle(client):
    response = client.post(
        "/v1/auth/register",
        json={"handle": "founder", "email": "f@example.com", "password": "x" * 12},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_handle"


def test_login_failure_is_generic(client, make_user):
    account = make_user()
    wrong = client.post("/v1/auth/login", json={"email": account.email, "password": "nope"})
    unknown = client.post("/v1/auth/login", json={"email": "who@example.com", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_cookie_writes_require_client_header(client):
    client.post(
        "/v1/auth/register",
        json={"handle": "csrf", "email": "c@example.com", "password": "x" * 12},
    )
    blocked = client.patch("/v1/me/profile", json={"bio": "hello"})
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "csrf_check_failed"
    allowed = client.patch(
        "/v1/me/profile", json={"bio": "hello"}, headers={"X-Agora-Client": "web"}
    )
    assert allowed.status_code == 200


def test_logout_revokes_session(client, make_user):
    account = make_user()
    assert client.post("/v1/auth/logout", headers=account.headers).status_code == 204
    assert client.get("/v1/me", headers=account.headers).status_code == 401


def test_totp_codes_cannot_be_replayed(client, make_user):
    account = make_user()
    secret = client.post("/v1/me/totp/enroll", headers=account.headers).json()["secret"]
    code = security.totp_now(secret)
    assert (
        client.post("/v1/me/totp/confirm", headers=account.headers, json={"code": code}).status_code
        == 204
    )
    replay = client.post(
        "/v1/auth/step-up",
        headers=account.headers,
        json={"password": account.password, "code": code},
    )
    assert replay.status_code == 401
    fresh = client.post(
        "/v1/auth/step-up",
        headers=account.headers,
        json={"password": account.password, "code": security.totp_now(secret, time.time() + 30)},
    )
    assert fresh.status_code == 200


def test_step_up_requires_totp(client, make_user):
    account = make_user()
    response = client.post(
        "/v1/auth/step-up",
        headers=account.headers,
        json={"password": account.password, "code": "123456"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "totp_required"


def test_single_founder_enforced_by_database(database, make_user):
    import pytest
    from sqlalchemy.exc import IntegrityError

    from agora.errors import Conflict
    from agora.identity import service

    first, second = make_user(), make_user()
    with database.transaction() as db:
        service.assign_founder(db, first.handle, operator="test")
    with pytest.raises(Conflict), database.transaction() as db:
        service.assign_founder(db, second.handle, operator="test")
    with pytest.raises(IntegrityError), database.transaction() as db:
        db.execute(
            text(
                "INSERT INTO role_grants (id, user_id, role, granted_by) "
                "SELECT gen_random_uuid(), id, 'founder', 'sql' FROM users "
                "WHERE actor_id = :actor"
            ),
            {"actor": second.actor_id},
        )
    with database.transaction() as db:
        service.assign_founder(db, second.handle, operator="test", transfer=True)
        assert service.current_founder(db).actor_id == second.actor_id


def test_audit_log_is_append_only(database, make_user):
    import pytest
    from sqlalchemy.exc import DBAPIError

    from agora.identity import service

    account = make_user()
    with database.transaction() as db:
        service.assign_founder(db, account.handle, operator="test")
    with pytest.raises(DBAPIError, match="append-only"), database.transaction() as db:
        db.execute(text("UPDATE audit_events SET action = 'tampered'"))
    with pytest.raises(DBAPIError, match="append-only"), database.transaction() as db:
        db.execute(text("DELETE FROM audit_events"))
