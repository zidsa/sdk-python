"""Tests for the Auth credentials object."""

from zid.auth import Auth, TokenResponse

SECRETS = {
    "authorization": "partner-authorization-secret",
    "store_token": "store-token-secret",
    "refresh_token": "refresh-token-secret",
    "client_secret": "client-secret-value",
}


def make_auth() -> Auth:
    return Auth(
        authorization=SECRETS["authorization"],
        store_token=SECRETS["store_token"],
        store_id=1234,
        refresh_token=SECRETS["refresh_token"],
        client_id="client-id-value",
        client_secret=SECRETS["client_secret"],
        redirect_uri="https://example.com/callback",
    )


class TestAuthRepr:
    def test_repr_does_not_contain_secrets(self):
        text = repr(make_auth())
        for secret in SECRETS.values():
            assert secret not in text

    def test_str_does_not_contain_secrets(self):
        text = str(make_auth())
        for secret in SECRETS.values():
            assert secret not in text

    def test_repr_keeps_non_secret_fields(self):
        text = repr(make_auth())
        assert "store_id=1234" in text
        assert "role='Manager'" in text
        assert "client_id='client-id-value'" in text

    def test_values_are_still_available(self):
        auth = make_auth()
        assert auth.authorization == SECRETS["authorization"]
        assert auth.store_token == SECRETS["store_token"]
        assert auth.refresh_token == SECRETS["refresh_token"]
        assert auth.client_secret == SECRETS["client_secret"]

    def test_repr_of_auth_with_only_authorization(self):
        text = repr(Auth(authorization="only-authorization-secret"))
        assert "only-authorization-secret" not in text
        assert text.startswith("Auth(")


class TestTokenResponseRepr:
    def test_repr_does_not_contain_tokens(self):
        tokens = TokenResponse.from_dict(
            {
                "access_token": "access-token-secret",
                "authorization": "authorization-secret",
                "refresh_token": "new-refresh-token-secret",
                "expires_in": 3600,
            }
        )
        text = repr(tokens)
        assert "access-token-secret" not in text
        assert "authorization-secret" not in text
        assert "new-refresh-token-secret" not in text
        assert "expires_in=3600" in text
        assert tokens.access_token == "access-token-secret"
