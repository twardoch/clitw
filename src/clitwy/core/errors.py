# this_file: src/clitwy/core/errors.py
"""Service failures with stable CLI and HTTP translations."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from clitwy.core.models import RunResult


class ClitwyError(Exception):
    result: "RunResult | None" = None
    exit_code = 1
    http_status = 500


class AuthRequired(ClitwyError):
    exit_code = 77
    http_status = 401


class Unconfigured(ClitwyError):
    exit_code = 78
    http_status = 422


class RateLimited(ClitwyError):
    exit_code = 75
    http_status = 429


class BridgeUnavailable(ClitwyError):
    exit_code = 69
    http_status = 503


class PrereqMissing(ClitwyError):
    exit_code = 69
    http_status = 424


class NotInstalled(ClitwyError):
    exit_code = 66
    http_status = 404


class WriteBlocked(ClitwyError):
    exit_code = 77
    http_status = 403
