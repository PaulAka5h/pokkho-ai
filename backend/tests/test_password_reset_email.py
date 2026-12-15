import asyncio
from contextlib import asynccontextmanager
import json
import logging
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from starlette.background import BackgroundTasks
from starlette.requests import Request

from app.auth import router as auth_router
from app.auth.sender import ResendPasswordResetSender
from app.config import Settings
from app.main import create_app

pytestmark = pytest.mark.no_database


def _sender(handler):
    return ResendPasswordResetSender(
        api_key=SecretStr("resend-test-secret"),
        email_from="PokkhoAI <auth@example.com>",
        app_origin="https://pokkho.example",
        transport=httpx.MockTransport(handler),
    )


def test_sender_posts_reset_link_with_bounded_timeout() -> None:
    captured = {}
    token = "test-reset-token-value"

    def handle(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        captured["body"] = request.read().decode()
        return httpx.Response(200, json={"id": "email-id"})

    _sender(handle).send_reset("lawyer@example.com", token)

    request = captured["request"]
    assert str(request.url) == "https://api.resend.com/emails"
    assert request.headers["Authorization"] == "Bearer resend-test-secret"
    assert request.extensions["timeout"]["read"] == 10
    payload = json.loads(captured["body"])
    assert payload["to"] == ["lawyer@example.com"]
    assert (
        "https://pokkho.example/lawyer/reset-password#token=" + token
        in payload["text"]
    )


def test_sender_failure_logs_no_credentials_or_reset_link(caplog) -> None:
    token = "private-reset-token"
    api_key = "private-resend-key"
    link = f"https://pokkho.example/lawyer/reset-password#token={token}"

    def fail(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text=f"{api_key} {link}")

    with caplog.at_level(logging.INFO):
        _sender(fail).send_reset("lawyer@example.com", token)

    assert "password_reset.email_failed" in caplog.text
    assert api_key not in caplog.text
    assert token not in caplog.text
    assert link not in caplog.text


def test_forgot_password_only_queues_for_active_lawyers(monkeypatch) -> None:
    async def run() -> None:
        app = create_app(
            Settings(
                app_env="test",
                app_origin="http://localhost:3000",
                resend_api_key=SecretStr("test-resend-key"),
                email_from="PokkhoAI <auth@example.com>",
                llm_provider="ollama",
                llm_approved_providers="ollama",
                llm_fallback_chain="ollama",
            )
        )
        users = {
            "lawyer@example.com": {
                "user_id": uuid4(), "user_role": "lawyer", "user_status": "active"
            },
            "client@example.com": {
                "user_id": uuid4(), "user_role": "client", "user_status": "active"
            },
            "inactive@example.com": {
                "user_id": uuid4(), "user_role": "lawyer", "user_status": "inactive"
            },
            "limited@example.com": {
                "user_id": uuid4(), "user_role": "lawyer", "user_status": "active"
            },
        }
        sent_to: list[str] = []
        email_limits: list[object] = []

        async def find_user(_session_factory, email):
            return users.get(email)

        async def consume_user_limit(_session_factory, user_id, _rule):
            email_limits.append(user_id)
            return user_id != users["limited@example.com"]["user_id"]

        @asynccontextmanager
        async def user_transaction(_session_factory, _user_id):
            class FakeSession:
                async def execute(self, *_args, **_kwargs):
                    return None

            yield FakeSession()

        monkeypatch.setattr(auth_router, "find_login_user", find_user)
        monkeypatch.setattr(
            auth_router, "consume_login_attempt", lambda *_args: _allow()
        )
        monkeypatch.setattr(auth_router, "consume_user_quota", consume_user_limit)
        monkeypatch.setattr(auth_router, "user_transaction", user_transaction)
        monkeypatch.setattr(
            ResendPasswordResetSender,
            "send_reset",
            lambda _sender, email, _token: sent_to.append(email),
        )

        async def call(email: str):
            request = Request(
                {
                    "type": "http",
                    "method": "POST",
                    "path": "/api/v1/auth/password/forgot",
                    "headers": [],
                    "client": ("127.0.0.1", 1234),
                    "server": ("testserver", 80),
                    "scheme": "http",
                    "query_string": b"",
                    "app": app,
                }
            )
            tasks = BackgroundTasks()
            response = await auth_router.password_forgot(
                request,
                tasks,
                object(),
                auth_router.PasswordForgotRequest(email=email),
            )
            await tasks()
            return response

        responses = [
            await call(email)
            for email in (
                "unknown@example.com",
                "client@example.com",
                "inactive@example.com",
                "limited@example.com",
                "lawyer@example.com",
            )
        ]

        assert [response.message for response in responses] == [
            "If the account exists, a reset link was sent."
        ] * 5
        assert sent_to == ["lawyer@example.com"]
        assert email_limits == [
            users["limited@example.com"]["user_id"],
            users["lawyer@example.com"]["user_id"],
        ]

    asyncio.run(run())


def test_forgot_password_without_resend_configuration_is_not_configured() -> None:
    async def run() -> None:
        app = create_app(
            Settings(
                app_env="test",
                resend_api_key=None,
                email_from=None,
                llm_provider="ollama",
                llm_approved_providers="ollama",
                llm_fallback_chain="ollama",
            )
        )
        request = Request(
            {
                "type": "http",
                "method": "POST",
                "path": "/api/v1/auth/password/forgot",
                "headers": [],
                "client": ("127.0.0.1", 1234),
                "server": ("testserver", 80),
                "scheme": "http",
                "query_string": b"",
                "app": app,
            }
        )
        with pytest.raises(auth_router.HTTPException) as raised:
            await auth_router.password_forgot(
                request,
                BackgroundTasks(),
                object(),
                auth_router.PasswordForgotRequest(email="lawyer@example.com"),
            )
        assert raised.value.status_code == 503
        assert "NOT_CONFIGURED" in raised.value.detail

    asyncio.run(run())


def test_forgot_password_rejects_rate_limited_ip(monkeypatch) -> None:
    async def run() -> None:
        app = create_app(
            Settings(
                app_env="test",
                resend_api_key=SecretStr("test-resend-key"),
                email_from="PokkhoAI <auth@example.com>",
                llm_provider="ollama",
                llm_approved_providers="ollama",
                llm_fallback_chain="ollama",
            )
        )
        request = Request(
            {
                "type": "http",
                "method": "POST",
                "path": "/api/v1/auth/password/forgot",
                "headers": [],
                "client": ("127.0.0.1", 1234),
                "server": ("testserver", 80),
                "scheme": "http",
                "query_string": b"",
                "app": app,
            }
        )

        async def reject_ip(*_args):
            return False

        async def should_not_lookup_user(*_args):
            raise AssertionError("rate-limited request must stop before account lookup")

        monkeypatch.setattr(auth_router, "consume_login_attempt", reject_ip)
        monkeypatch.setattr(auth_router, "find_login_user", should_not_lookup_user)
        with pytest.raises(auth_router.HTTPException) as raised:
            await auth_router.password_forgot(
                request,
                BackgroundTasks(),
                object(),
                auth_router.PasswordForgotRequest(email="lawyer@example.com"),
            )

        assert raised.value.status_code == 429

    asyncio.run(run())


async def _allow() -> bool:
    return True
