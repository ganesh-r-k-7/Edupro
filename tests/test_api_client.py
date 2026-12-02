"""
test_api_client.py — Tests for the EduPro API client.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import httpx
import pytest

from app.api_client import (
    EnrollmentPredictionClient,
    APIClientError,
    APIConfigurationError,
    APIAuthenticationError,
    APIValidationError,
    APIRateLimitError,
    APIServiceUnavailableError,
    APIConnectionError,
    APIServerError,
    predict_enrollment,
)


class TestEnrollmentPredictionClient:
    """Tests for the EnrollmentPredictionClient class."""

    def test_init_with_explicit_args(self):
        """Test client initialization with explicit arguments."""
        client = EnrollmentPredictionClient(
            base_url="http://localhost:8000",
            api_key="test-key",
            timeout=5.0,
            api_key_header="X-Custom-Key",
        )
        assert client.base_url == "http://localhost:8000"
        assert client.api_key == "test-key"
        assert client.timeout == 5.0
        assert client.api_key_header == "X-Custom-Key"

    def test_init_with_env_vars(self, monkeypatch):
        """Test client initialization from environment variables."""
        monkeypatch.setenv("API_BASE_URL", "http://env:8000")
        monkeypatch.setenv("API_KEY", "env-key")

        client = EnrollmentPredictionClient()
        assert client.base_url == "http://env:8000"
        assert client.api_key == "env-key"

    def test_ensure_configured_raises_without_base_url(self):
        """Test that _ensure_configured raises when base_url is missing."""
        client = EnrollmentPredictionClient(base_url="", api_key="key")
        with pytest.raises(APIConfigurationError) as exc_info:
            client._ensure_configured()
        assert "API_BASE_URL not configured" in str(exc_info.value)

    def test_ensure_configured_raises_without_api_key(self):
        """Test that _ensure_configured raises when api_key is missing."""
        client = EnrollmentPredictionClient(base_url="http://localhost:8000", api_key="")
        with pytest.raises(APIConfigurationError) as exc_info:
            client._ensure_configured()
        assert "API_KEY not configured" in str(exc_info.value)

    def test_ensure_configured_passes_when_both_set(self):
        """Test that _ensure_configured passes when both are set."""
        client = EnrollmentPredictionClient(base_url="http://localhost:8000", api_key="key")
        client._ensure_configured()  # Should not raise

    def test_predict_enrollment_validates_inputs(self):
        """Test that predict_enrollment validates inputs before sending."""
        client = EnrollmentPredictionClient(base_url="http://localhost:8000", api_key="key")

        # Invalid category
        with pytest.raises(APIValidationError) as exc_info:
            client.predict_enrollment(
                course_category="InvalidCategory",
                course_level="Beginner",
                course_price=100.0,
                course_duration=20.0,
                teacher_experience=5.0,
                teacher_rating=4.0,
            )
        assert "course_category must be one of" in str(exc_info.value)

        # Invalid price
        with pytest.raises(APIValidationError) as exc_info:
            client.predict_enrollment(
                course_category="Programming",
                course_level="Beginner",
                course_price=600.0,
                course_duration=20.0,
                teacher_experience=5.0,
                teacher_rating=4.0,
            )
        assert "course_price must be between" in str(exc_info.value)

    @patch("app.api_client.httpx.Client")
    def test_predict_enrollment_success(self, mock_client_class):
        """Test successful prediction response."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "predicted_enrollment": 25.5,
            "model_name": "test_model",
            "model_version": "v1.pkl",
            "features_used": ["feature1", "feature2"],
        }
        mock_client.post.return_value = mock_response

        client = EnrollmentPredictionClient(base_url="http://localhost:8000", api_key="key")
        result = client.predict_enrollment(
            course_category="Programming",
            course_level="Beginner",
            course_price=100.0,
            course_duration=20.0,
            teacher_experience=5.0,
            teacher_rating=4.0,
        )

        assert result["predicted_enrollment"] == 25.5
        assert result["model_name"] == "test_model"
        assert result["model_version"] == "v1.pkl"
        mock_client.post.assert_called_once()

    @patch("app.api_client.httpx.Client")
    def test_predict_enrollment_401_raises_authentication_error(self, mock_client_class):
        """Test that 401 raises APIAuthenticationError."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.json.return_value = {"message": "Invalid API key", "details": None}
        mock_client.post.return_value = mock_response

        client = EnrollmentPredictionClient(base_url="http://localhost:8000", api_key="key")
        with pytest.raises(APIAuthenticationError) as exc_info:
            client.predict_enrollment(
                course_category="Programming",
                course_level="Beginner",
                course_price=100.0,
                course_duration=20.0,
                teacher_experience=5.0,
                teacher_rating=4.0,
            )
        assert "Invalid API key" in str(exc_info.value)
        assert exc_info.value.status_code == 401

    @patch("app.api_client.httpx.Client")
    def test_predict_enrollment_422_raises_validation_error(self, mock_client_class):
        """Test that 422 raises APIValidationError."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        mock_response = MagicMock()
        mock_response.status_code = 422
        mock_response.json.return_value = {"message": "Validation failed", "details": {"field": "course_price"}}
        mock_client.post.return_value = mock_response

        client = EnrollmentPredictionClient(base_url="http://localhost:8000", api_key="key")
        with pytest.raises(APIValidationError) as exc_info:
            client.predict_enrollment(
                course_category="Programming",
                course_level="Beginner",
                course_price=100.0,
                course_duration=20.0,
                teacher_experience=5.0,
                teacher_rating=4.0,
            )
        assert "Validation failed" in str(exc_info.value)
        assert exc_info.value.status_code == 422

    @patch("app.api_client.httpx.Client")
    def test_predict_enrollment_429_raises_rate_limit_error(self, mock_client_class):
        """Test that 429 raises APIRateLimitError."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_response.json.return_value = {"message": "Rate limit exceeded", "details": {"retry_after": 60}}
        mock_client.post.return_value = mock_response

        client = EnrollmentPredictionClient(base_url="http://localhost:8000", api_key="key")
        with pytest.raises(APIRateLimitError) as exc_info:
            client.predict_enrollment(
                course_category="Programming",
                course_level="Beginner",
                course_price=100.0,
                course_duration=20.0,
                teacher_experience=5.0,
                teacher_rating=4.0,
            )
        assert "Rate limit exceeded" in str(exc_info.value)
        assert exc_info.value.status_code == 429

    @patch("app.api_client.httpx.Client")
    def test_predict_enrollment_503_raises_service_unavailable(self, mock_client_class):
        """Test that 503 raises APIServiceUnavailableError."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        mock_response = MagicMock()
        mock_response.status_code = 503
        mock_response.json.return_value = {"message": "Model not loaded", "details": None}
        mock_client.post.return_value = mock_response

        client = EnrollmentPredictionClient(base_url="http://localhost:8000", api_key="key")
        with pytest.raises(APIServiceUnavailableError) as exc_info:
            client.predict_enrollment(
                course_category="Programming",
                course_level="Beginner",
                course_price=100.0,
                course_duration=20.0,
                teacher_experience=5.0,
                teacher_rating=4.0,
            )
        assert "Model not loaded" in str(exc_info.value)
        assert exc_info.value.status_code == 503

    @patch("app.api_client.httpx.Client")
    def test_predict_enrollment_500_raises_server_error(self, mock_client_class):
        """Test that 500 raises APIServerError."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.json.return_value = {"message": "Internal server error", "details": None}
        mock_client.post.return_value = mock_response

        client = EnrollmentPredictionClient(base_url="http://localhost:8000", api_key="key")
        with pytest.raises(APIServerError) as exc_info:
            client.predict_enrollment(
                course_category="Programming",
                course_level="Beginner",
                course_price=100.0,
                course_duration=20.0,
                teacher_experience=5.0,
                teacher_rating=4.0,
            )
        assert "Internal server error" in str(exc_info.value)
        assert exc_info.value.status_code == 500

    @patch("app.api_client.httpx.Client")
    def test_predict_enrollment_timeout_raises_connection_error(self, mock_client_class):
        """Test that timeout raises APIConnectionError."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_client.post.side_effect = httpx.TimeoutException("Request timed out")

        client = EnrollmentPredictionClient(base_url="http://localhost:8000", api_key="key")
        with pytest.raises(APIConnectionError) as exc_info:
            client.predict_enrollment(
                course_category="Programming",
                course_level="Beginner",
                course_price=100.0,
                course_duration=20.0,
                teacher_experience=5.0,
                teacher_rating=4.0,
            )
        assert "timed out" in str(exc_info.value)

    @patch("app.api_client.httpx.Client")
    def test_predict_enrollment_connect_error_raises_connection_error(self, mock_client_class):
        """Test that connection error raises APIConnectionError."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        mock_client.post.side_effect = httpx.ConnectError("Connection refused")

        client = EnrollmentPredictionClient(base_url="http://localhost:8000", api_key="key")
        with pytest.raises(APIConnectionError) as exc_info:
            client.predict_enrollment(
                course_category="Programming",
                course_level="Beginner",
                course_price=100.0,
                course_duration=20.0,
                teacher_experience=5.0,
                teacher_rating=4.0,
            )
        assert "Failed to connect" in str(exc_info.value)

    @patch("app.api_client.httpx.Client")
    def test_health_check_success(self, mock_client_class):
        """Test successful health check."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "status": "healthy",
            "model_available": True,
            "model_name": "test_model",
            "model_version": "v1.pkl",
        }
        mock_client.get.return_value = mock_response

        client = EnrollmentPredictionClient(base_url="http://localhost:8000", api_key="key")
        result = client.health_check()

        assert result["status"] == "healthy"
        assert result["model_available"] is True
        mock_client.get.assert_called_once_with("/health")

    @patch("app.api_client.httpx.Client")
    def test_context_manager_closes_client(self, mock_client_class):
        """Test that context manager properly closes the client."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"predicted_enrollment": 10.0}
        mock_client.post.return_value = mock_response

        with EnrollmentPredictionClient(base_url="http://localhost:8000", api_key="key") as client:
            client.predict_enrollment(
                course_category="Programming",
                course_level="Beginner",
                course_price=100.0,
                course_duration=20.0,
                teacher_experience=5.0,
                teacher_rating=4.0,
            )

        mock_client.close.assert_called_once()

    def test_convenience_function_predict_enrollment(self, monkeypatch):
        """Test the convenience predict_enrollment function."""
        with patch("app.api_client.EnrollmentPredictionClient") as mock_client_class:
            mock_client = MagicMock()
            mock_client_class.return_value.__enter__.return_value = mock_client
            mock_client.predict_enrollment.return_value = {"predicted_enrollment": 15.0}

            result = predict_enrollment(
                course_category="Programming",
                course_level="Beginner",
                course_price=100.0,
                course_duration=20.0,
                teacher_experience=5.0,
                teacher_rating=4.0,
                base_url="http://localhost:8000",
                api_key="key",
            )

            assert result["predicted_enrollment"] == 15.0
            mock_client_class.assert_called_once_with(base_url="http://localhost:8000", api_key="key")
            mock_client.predict_enrollment.assert_called_once()


class TestAPIClientIntegration:
    """Integration tests for the API client with utils module."""

    def test_predict_enrollment_via_api_returns_error_when_not_configured(self):
        """Test that predict_enrollment_via_api returns error when client not configured."""
        from app import utils

        # Mock get_api_client to return None (not configured)
        with patch.object(utils, "get_api_client", return_value=None):
            result, error = utils.predict_enrollment_via_api(
                course_category="Programming",
                course_level="Beginner",
                course_price=100.0,
                course_duration=20.0,
                teacher_experience=5.0,
                teacher_rating=4.0,
            )
            assert result is None
            assert "API client not available" in error

    def test_predict_enrollment_via_api_handles_authentication_error(self):
        """Test that predict_enrollment_via_api handles authentication errors."""
        from app import utils
        from app.api_client import APIAuthenticationError

        mock_client = MagicMock()
        mock_client.predict_enrollment.side_effect = APIAuthenticationError("Invalid key")

        with patch.object(utils, "get_api_client", return_value=mock_client):
            result, error = utils.predict_enrollment_via_api(
                course_category="Programming",
                course_level="Beginner",
                course_price=100.0,
                course_duration=20.0,
                teacher_experience=5.0,
                teacher_rating=4.0,
            )
            assert result is None
            assert "Authentication failed" in error

    def test_predict_enrollment_via_api_handles_validation_error(self):
        """Test that predict_enrollment_via_api handles validation errors."""
        from app import utils
        from app.api_client import APIValidationError

        mock_client = MagicMock()
        mock_client.predict_enrollment.side_effect = APIValidationError("Invalid price")

        with patch.object(utils, "get_api_client", return_value=mock_client):
            result, error = utils.predict_enrollment_via_api(
                course_category="Programming",
                course_level="Beginner",
                course_price=100.0,
                course_duration=20.0,
                teacher_experience=5.0,
                teacher_rating=4.0,
            )
            assert result is None
            assert "Invalid input" in error

    def test_predict_enrollment_via_api_handles_rate_limit_error(self):
        """Test that predict_enrollment_via_api handles rate limit errors."""
        from app import utils
        from app.api_client import APIRateLimitError

        mock_client = MagicMock()
        mock_client.predict_enrollment.side_effect = APIRateLimitError("Rate limited")

        with patch.object(utils, "get_api_client", return_value=mock_client):
            result, error = utils.predict_enrollment_via_api(
                course_category="Programming",
                course_level="Beginner",
                course_price=100.0,
                course_duration=20.0,
                teacher_experience=5.0,
                teacher_rating=4.0,
            )
            assert result is None
            assert "Rate limit exceeded" in error

    def test_predict_enrollment_via_api_handles_service_unavailable(self):
        """Test that predict_enrollment_via_api handles service unavailable."""
        from app import utils
        from app.api_client import APIServiceUnavailableError

        mock_client = MagicMock()
        mock_client.predict_enrollment.side_effect = APIServiceUnavailableError("Model not loaded")

        with patch.object(utils, "get_api_client", return_value=mock_client):
            result, error = utils.predict_enrollment_via_api(
                course_category="Programming",
                course_level="Beginner",
                course_price=100.0,
                course_duration=20.0,
                teacher_experience=5.0,
                teacher_rating=4.0,
            )
            assert result is None
            assert "temporarily unavailable" in error

    def test_predict_enrollment_via_api_handles_connection_error(self):
        """Test that predict_enrollment_via_api handles connection errors."""
        from app import utils
        from app.api_client import APIConnectionError

        mock_client = MagicMock()
        mock_client.predict_enrollment.side_effect = APIConnectionError("Connection refused")

        with patch.object(utils, "get_api_client", return_value=mock_client):
            result, error = utils.predict_enrollment_via_api(
                course_category="Programming",
                course_level="Beginner",
                course_price=100.0,
                course_duration=20.0,
                teacher_experience=5.0,
                teacher_rating=4.0,
            )
            assert result is None
            assert "Cannot connect" in error

    def test_check_api_health_returns_error_when_not_configured(self):
        """Test that check_api_health returns error when client not configured."""
        from app import utils

        with patch.object(utils, "get_api_client", return_value=None):
            result, error = utils.check_api_health()
            assert result is None
            assert "not configured" in error