import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.main import app
from app.modules.auth.dependencies import get_current_user
from app.modules.learning import service
from app.modules.learning.models import PracticeAnswer
from app.modules.texts.models import Difficulty
from app.modules.users.models import User, UserRole


@pytest.fixture()
def client_and_user(db_session):
    user = User(email=f"{uuid.uuid4()}@phrasefluency.app", password_hash="x", role=UserRole.USER)
    db_session.add(user)
    db_session.flush()
    service.choose_level(db_session, user.id, Difficulty.B2)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        yield TestClient(app), user
    finally:
        app.dependency_overrides.clear()


class TestPracticeCalendarEndpoint:
    def test_returns_the_month_with_each_day_classified(self, client_and_user, db_session):
        client, user = client_and_user
        learning_state = service.get_or_create_learning_state(db_session, user.id)
        learning_state.practice_tracking_started_at = datetime(2026, 11, 10, 12, tzinfo=timezone.utc)
        for _ in range(37):
            db_session.add(
                PracticeAnswer(
                    user_id=user.id,
                    series_goal=25,
                    created_at=datetime(2026, 11, 15, 15, tzinfo=timezone.utc),
                )
            )
        db_session.commit()

        response = client.get(
            "/api/v1/learning/practice-calendar",
            params={"year": 2026, "month": 11, "tz": "America/Toronto"},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["first_month"] == "2026-11-01"
        assert len(body["days"]) == 30
        days = {entry["day"]: entry for entry in body["days"]}
        assert days["2026-11-09"]["state"] == "BEFORE_TRACKING"
        assert days["2026-11-15"] == {
            "day": "2026-11-15",
            "state": "PARTIAL",
            "series_count": 1.48,
            "answer_count": 37,
        }

    def test_rejects_an_unknown_time_zone(self, client_and_user):
        client, _ = client_and_user

        response = client.get(
            "/api/v1/learning/practice-calendar",
            params={"year": 2026, "month": 11, "tz": "Nowhere/Bogus"},
        )

        assert response.status_code == 422

    def test_rejects_an_invalid_month(self, client_and_user):
        client, _ = client_and_user

        response = client.get("/api/v1/learning/practice-calendar", params={"year": 2026, "month": 13})

        assert response.status_code == 422
