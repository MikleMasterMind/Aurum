from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, update

from app.db.auth_tables import LOGIN_ATTEMPTS

from app.main import app
from tests.helpers import money, txn_payload


async def test_client_access_and_financial_isolation(client):
    """Check cabinet isolation, unrestricted client creation, and access revocation."""
    owner_accounts = (await client.get("/accounts")).json()
    new_clients = []
    for index in range(11):
        created = await client.post("/clients", json={"login": f"client-{index}"})
        assert created.status_code == 201, created.text
        new_clients.append(created.json())

    listed = await client.get("/clients")
    assert listed.status_code == 200
    assert {row["id"] for row in listed.json()} == {row["id"] for row in new_clients}

    first, second = new_clients[:2]
    transport = ASGITransport(app=app)
    async with (
        AsyncClient(transport=transport, base_url="http://test/api") as customer,
        AsyncClient(transport=transport, base_url="http://test/api") as other,
    ):
        assert (await customer.get("/accounts")).status_code == 401
        for connection, user in ((customer, first), (other, second)):
            result = await connection.post("/auth/login", json={key: user[key] for key in ("login", "password")})
            assert result.status_code == 200, result.text
        assert (await customer.get("/clients")).status_code == 403
        account_id = owner_accounts[0]["id"]
        result = await customer.patch(f"/accounts/{account_id}", json={"name": "Client fixture"})
        assert result.status_code == 200, result.text
        assert (await customer.get("/accounts")).json()[0]["name"] == "Client fixture"
        assert (await client.get("/accounts")).json() == owner_accounts
        assert (await other.get("/accounts")).json()[0]["name"] == owner_accounts[0]["name"]

        categories = (await customer.get("/categories")).json()
        category_id = next(item["id"] for item in categories if item["name"] == "Groceries")
        transaction = await customer.post("/transactions", json=txn_payload(account_id, category_id=category_id))
        assert transaction.status_code == 201, transaction.text
        query = {"description": transaction.json()["description"], "type": "expense"}
        matches = await customer.post("/transactions/similar", json=query)
        assert matches.json()["suggested_category_id"] == category_id
        assert (await client.post("/transactions/similar", json=query)).json()["items"] == []
        for connection, total in ((customer, 10), (other, 0), (client, 0)):
            report = await connection.get("/reports/category-spending", params={"category_id": category_id})
            assert report.status_code == 200
            assert money(report.json()["total_amount"]) == total

        exported = await customer.get("/backup/export")
        assert exported.status_code == 200
        assert exported.json()["accounts"][0]["name"] == "Client fixture"
        assert (await customer.post("/backup/import", json=exported.json())).status_code == 200
        assert (await client.get("/accounts")).json() == owner_accounts

        mismatched = await customer.patch(
            f"/accounts/{account_id}", json={"name": "Wrong cabinet"},
            headers={"X-Aurum-Cabinet": second["id"]},
        )
        assert mismatched.status_code == 401
        assert (await customer.get("/accounts")).json()[0]["name"] == "Client fixture"

        assert (await client.patch(f"/clients/{first['id']}", json={"active": False})).status_code == 204
        assert (await customer.get("/accounts")).status_code == 401
        assert (await client.patch(f"/clients/{first['id']}", json={"active": True})).status_code == 204
        assert (await customer.post("/auth/login", json={"login": first["login"], "password": first["password"]})).status_code == 200
        assert (await customer.get("/accounts")).json()[0]["name"] == "Client fixture"
        reset = await client.post(f"/clients/{first['id']}/password")
        assert reset.status_code == 200
        assert (await customer.get("/accounts")).status_code == 401
        initial_password = reset.json()["password"]
        logged_in = await customer.post("/auth/login", json={"login": first["login"], "password": initial_password})
        assert logged_in.status_code == 200

        change = await customer.post(
            "/auth/password", json={"current_password": initial_password, "password": "new-fixture-password"},
        )
        assert change.status_code == 204
        assert (await customer.get("/accounts")).status_code == 200
        assert (await customer.post("/auth/logout")).status_code == 204
        assert (await customer.get("/accounts")).status_code == 401
        assert (await customer.post(
            "/auth/login", json={"login": first["login"], "password": "new-fixture-password"},
        )).status_code == 200


async def test_login_rate_limit_and_expired_window(client, test_sessionmaker):
    """Check that sign-in is throttled and resumes after the rate window expires."""
    headers = {"X-Real-IP": "192.0.2.1"}
    credentials = {"login": "test-owner", "password": "invalid-fixture-password"}

    for _ in range(20):
        assert (await client.post("/auth/login", json=credentials, headers=headers)).status_code == 401
    assert (await client.post("/auth/login", json=credentials, headers=headers)).status_code == 429

    async with test_sessionmaker.begin() as session:
        await session.execute(
            update(LOGIN_ATTEMPTS)
            .where(LOGIN_ATTEMPTS.c.source == headers["X-Real-IP"])
            .values(expires=func.now())
        )

    assert (await client.post("/auth/login", json=credentials, headers=headers)).status_code == 401
