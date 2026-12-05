def test_public_registration_is_disabled(client, app):
    response = client.post(
        "/register",
        data={
            "username": "newuser",
            "email": "newuser@example.com",
            "password": "newpassword123",
            "password_confirm": "newpassword123",
            "user_type": "student",
        },
        follow_redirects=True,
    )
    assert b"Registration is only available through administrators" in response.data

    from app.models import User

    with app.app_context():
        assert User.query.filter_by(username="newuser").first() is None


def test_login_with_valid_credentials(client, student_user):
    response = client.post(
        "/login",
        data={"username": "student", "password": "password"},
        follow_redirects=True,
    )
    assert b"dashboard" in response.data or b"Logout" in response.data


def test_invalid_login(client, student_user):
    response = client.post(
        "/login",
        data={"username": "student", "password": "wrongpassword"},
        follow_redirects=True,
    )
    assert b"Invalid username or password" in response.data

    response = client.post(
        "/login",
        data={"username": "ghost", "password": "irrelevant"},
        follow_redirects=True,
    )
    assert b"Invalid username or password" in response.data


def test_logout(client, student_user):
    client.post(
        "/login",
        data={"username": "student", "password": "password"},
        follow_redirects=True,
    )
    response = client.get("/logout", follow_redirects=True)
    assert b"logged out" in response.data or b"Login" in response.data


def test_protected_page_requires_login(client):
    response = client.get("/dashboard")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
