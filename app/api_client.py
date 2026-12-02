"""
api_client.py — HTTP client for EduPro FastAPI prediction backend.

Provides a clean interface for the Streamlit dashboard to communicate
with the FastAPI enrollment prediction service.
"""

from __future__ import annotations

import os
from typing import Any

import httpx

from edup.config import (
    COURSE_CATEGORIES,
    COURSE_LEVELS,
    COURSE_TYPES,
    PAYMENT_METHODS,
    MAX_PRICE,
    MIN_PRICE,
    MAX_DURATION,
    MIN_DURATION,
    MAX_RATING,
    MIN_RATING,
    MAX_EXPERIENCE,
    MIN_EXPERIENCE,
)


class APIClientError(Exception):
    """Base exception for API client errors."""

    def __init__(self, message: str, status_code: int | None = None, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.details = details


class APIConfigurationError(APIClientError):
    """Raised when API client is not properly configured."""

    pass


class APIAuthenticationError(APIClientError):
    """Raised when authentication fails (401/403)."""

    pass


class APIValidationError(APIClientError):
    """Raised when request validation fails (422)."""

    pass


class APIRateLimitError(APIClientError):
    """Raised when rate limit is exceeded (429)."""

    pass


class APIServiceUnavailableError(APIClientError):
    """Raised when service is unavailable (503)."""

    pass


class APIServerError(APIClientError):
    """Raised when server returns an unexpected error (500)."""

    pass


class APIConnectionError(APIClientError):
    """Raised when connection to API fails."""

    pass


class EnrollmentPredictionClient:
    """
    Client for the EduPro enrollment prediction API.

    Reads configuration from environment variables and Streamlit secrets.
    Supports both local development and remote staging deployments.
    """

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout: float = 10.0,
        api_key_header: str = "X-API-Key",
    ):
        """
        Initialize the API client.

        Args:
            base_url: Base URL of the FastAPI service (e.g., "http://localhost:8000").
                      If not provided, reads from API_BASE_URL env var or secret.
            api_key: API key for authentication. If not provided, reads from
                     API_KEY env var or secret.
            timeout: Request timeout in seconds.
            api_key_header: Header name for API key authentication.
        """
        self.base_url = base_url or os.environ.get("API_BASE_URL")
        self.api_key = api_key or os.environ.get("API_KEY")
        self.timeout = timeout
        self.api_key_header = api_key_header

        self._client: httpx.Client | None = None

    @classmethod
    def from_streamlit_secrets(cls) -> EnrollmentPredictionClient:
        """
        Create client from Streamlit secrets.

        Reads API_BASE_URL and API_KEY from st.secrets.
        Falls back to environment variables if secrets not available.
        """
        try:
            import streamlit as st

            base_url = st.secrets.get("API_BASE_URL") or os.environ.get("API_BASE_URL")
            api_key = st.secrets.get("API_KEY") or os.environ.get("API_KEY")
        except Exception:
            base_url = os.environ.get("API_BASE_URL")
            api_key = os.environ.get("API_KEY")

        return cls(base_url=base_url, api_key=api_key)

    def _ensure_configured(self) -> None:
        """Validate that client is properly configured."""
        if not self.base_url:
            raise APIConfigurationError(
                "API_BASE_URL not configured. Set via environment variable, "
                "Streamlit secret, or constructor argument."
            )
        if not self.api_key:
            raise APIConfigurationError(
                "API_KEY not configured. Set via environment variable, "
                "Streamlit secret, or constructor argument."
            )

    def _get_client(self) -> httpx.Client:
        """Get or create the HTTP client."""
        if self._client is None:
            self._client = httpx.Client(
                base_url=self.base_url.rstrip("/"),
                timeout=httpx.Timeout(self.timeout, connect=5.0),
                headers={self.api_key_header: self.api_key} if self.api_key else {},
            )
        return self._client

    def close(self) -> None:
        """Close the HTTP client."""
        if self._client is not None:
            self._client.close()
            self._client = None

    def __enter__(self) -> EnrollmentPredictionClient:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def _handle_response(self, response: httpx.Response) -> dict[str, Any]:
        """Handle API response and raise appropriate exceptions."""
        if response.status_code == 200:
            return response.json()

        error_data = {}
        try:
            error_data = response.json()
        except Exception:
            error_data = {"message": response.text or "Unknown error"}

        message = error_data.get("message", f"HTTP {response.status_code}")
        details = error_data.get("details")

        if response.status_code in (401, 403):
            raise APIAuthenticationError(message, response.status_code, details)
        elif response.status_code == 422:
            raise APIValidationError(message, response.status_code, details)
        elif response.status_code == 429:
            raise APIRateLimitError(message, response.status_code, details)
        elif response.status_code == 503:
            raise APIServiceUnavailableError(message, response.status_code, details)
        elif response.status_code >= 500:
            raise APIServerError(message, response.status_code, details)
        else:
            raise APIClientError(message, response.status_code, details)

    def predict_enrollment(
        self,
        course_category: str,
        course_level: str,
        course_price: float,
        course_duration: float,
        teacher_experience: float,
        teacher_rating: float,
        course_type: str = "Paid",
        course_rating: float = 4.0,
        payment_method: str = "Credit Card",
    ) -> dict[str, Any]:
        """
        Request an enrollment prediction from the API.

        Args:
            course_category: Course category (must be in COURSE_CATEGORIES)
            course_level: Course level (must be in COURSE_LEVELS)
            course_price: Course price in USD
            course_duration: Course duration in hours
            teacher_experience: Teacher years of experience
            teacher_rating: Teacher rating (1-5)
            course_type: "Paid" or "Free"
            course_rating: Expected course rating (1-5)
            payment_method: Payment method (informational only)

        Returns:
            Dictionary with prediction results including:
            - predicted_enrollment: float
            - model_name: str | None
            - model_version: str | None
            - features_used: list[str]

        Raises:
            APIConfigurationError: If client not configured
            APIAuthenticationError: If authentication fails
            APIValidationError: If request validation fails
            APIRateLimitError: If rate limit exceeded
            APIServiceUnavailableError: If service unavailable (e.g., model not loaded)
            APIServerError: If unexpected server error
            APIConnectionError: If connection fails
        """
        self._ensure_configured()

        # Validate inputs locally before sending
        if course_category not in COURSE_CATEGORIES:
            raise APIValidationError(f"course_category must be one of {COURSE_CATEGORIES}")
        if course_level not in COURSE_LEVELS:
            raise APIValidationError(f"course_level must be one of {COURSE_LEVELS}")
        if course_type not in COURSE_TYPES:
            raise APIValidationError(f"course_type must be one of {COURSE_TYPES}")
        if payment_method not in PAYMENT_METHODS:
            raise APIValidationError(f"payment_method must be one of {PAYMENT_METHODS}")
        if not (MIN_PRICE <= course_price <= MAX_PRICE):
            raise APIValidationError(f"course_price must be between ${MIN_PRICE:.0f} and ${MAX_PRICE:.0f}")
        if not (MIN_DURATION <= course_duration <= MAX_DURATION):
            raise APIValidationError(f"course_duration must be between {MIN_DURATION:.0f} and {MAX_DURATION:.0f} hours")
        if not (MIN_RATING <= course_rating <= MAX_RATING):
            raise APIValidationError(f"course_rating must be between {MIN_RATING:.1f} and {MAX_RATING:.1f}")
        if not (MIN_RATING <= teacher_rating <= MAX_RATING):
            raise APIValidationError(f"teacher_rating must be between {MIN_RATING:.1f} and {MAX_RATING:.1f}")
        if not (MIN_EXPERIENCE <= teacher_experience <= MAX_EXPERIENCE):
            raise APIValidationError(f"teacher_experience must be between {MIN_EXPERIENCE} and {MAX_EXPERIENCE} years")

        payload = {
            "course_category": course_category,
            "course_level": course_level,
            "course_price": course_price,
            "course_duration": course_duration,
            "teacher_experience": teacher_experience,
            "teacher_rating": teacher_rating,
            "course_type": course_type,
            "course_rating": course_rating,
            "payment_method": payment_method,
        }

        client = self._get_client()
        try:
            response = client.post("/predict/enrollment", json=payload)
            return self._handle_response(response)
        except httpx.TimeoutException as exc:
            raise APIConnectionError(f"Request timed out after {self.timeout}s") from exc
        except httpx.ConnectError as exc:
            raise APIConnectionError(f"Failed to connect to {self.base_url}") from exc
        except httpx.RequestError as exc:
            raise APIConnectionError(f"Request failed: {exc}") from exc

    def health_check(self) -> dict[str, Any]:
        """
        Check API health.

        Returns:
            Dictionary with health status.
        """
        self._ensure_configured()

        client = self._get_client()
        try:
            response = client.get("/health")
            return self._handle_response(response)
        except httpx.TimeoutException as exc:
            raise APIConnectionError(f"Health check timed out after {self.timeout}s") from exc
        except httpx.ConnectError as exc:
            raise APIConnectionError(f"Failed to connect to {self.base_url}") from exc
        except httpx.RequestError as exc:
            raise APIConnectionError(f"Health check failed: {exc}") from exc


# Convenience function for simple usage
def predict_enrollment(
    course_category: str,
    course_level: str,
    course_price: float,
    course_duration: float,
    teacher_experience: float,
    teacher_rating: float,
    course_type: str = "Paid",
    course_rating: float = 4.0,
    payment_method: str = "Credit Card",
    base_url: str | None = None,
    api_key: str | None = None,
) -> dict[str, Any]:
    """
    Convenience function for one-off predictions.

    Creates a client, makes the prediction, and closes the connection.
    """
    with EnrollmentPredictionClient(base_url=base_url, api_key=api_key) as client:
        return client.predict_enrollment(
            course_category=course_category,
            course_level=course_level,
            course_price=course_price,
            course_duration=course_duration,
            teacher_experience=teacher_experience,
            teacher_rating=teacher_rating,
            course_type=course_type,
            course_rating=course_rating,
            payment_method=payment_method,
        )