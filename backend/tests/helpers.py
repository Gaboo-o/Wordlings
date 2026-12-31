ME = "/api/auth/me"
SIGNUP = "/api/auth/signup"
SECRET = "Fictional family passphrase #221"


def send(client, url, body=None, method="POST", token=None):
    if token is None:
        token = client.get(ME).json["csrf_token"]
    response = client.open(
        url, method=method, json=body, headers={"X-CSRFToken": token}
    )
    assert "no-store" in response.headers["Cache-Control"]
    return response
