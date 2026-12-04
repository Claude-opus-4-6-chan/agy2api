"""轻量级 Antigravity 上游 403 / 503 错误分类器。

目的：
- 区分真正封号（TOS_VIOLATION / 账号停用）与临时/环境问题（需验证、地区受限、单模型无权），避免误封正常凭证；
- 区分 503 中的全局模型容量耗尽（MODEL_CAPACITY_EXHAUSTED）与账号配额问题，不把全局容量波动归咎到具体账号。
"""

import json
from dataclasses import dataclass
from typing import Any, Optional, Tuple


@dataclass(frozen=True)
class Error403Decision:
    """403 错误分类决策。"""

    category: str
    disable_account: bool = False
    retry_switch: bool = False


@dataclass(frozen=True)
class Error503Decision:
    """503 错误分类决策。"""

    category: str
    is_model_capacity: bool = False


_TOS_VIOLATION_MARKERS: Tuple[str, ...] = (
    "violation of terms of service",
    "tos_violation",
    "service has been disabled in this account",
    "submit an appeal",
)

_ACCOUNT_PERMISSION_MARKERS: Tuple[str, ...] = (
    "authenticated account does not have permission",
    "account does not have permission",
    "account is not permitted",
    "account has been disabled",
    "account has been suspended",
    "access has been revoked",
)

_VALIDATION_MARKERS: Tuple[str, ...] = (
    "validation_required",
    "verify your account",
    "validation_url",
)

_LOCATION_MARKERS: Tuple[str, ...] = (
    "not currently available in your location",
    "not available in your location",
    "unsupported location",
    "location is not supported",
    "unsupported country",
    "region is not supported",
    "country is not supported",
    "location restriction",
    "geo restriction",
    "geographic restriction",
    "unsupported_location",
    "unsupported_region",
    "location_not_supported",
    "location_restricted",
    "location_unsupported",
    "region_not_supported",
    "unsupported_country",
)

_MODEL_MARKERS: Tuple[str, ...] = (
    "model is not available",
    "model is not permitted",
    "model access",
    "does not have access to model",
    "not allowed to use model",
)

_CAPACITY_REASONS = frozenset({"MODEL_CAPACITY_EXHAUSTED"})
_CAPACITY_ERROR_NUMBERS = frozenset({"2010"})
_CAPACITY_MESSAGE_MARKERS: Tuple[str, ...] = (
    "no capacity available for model",
    "no capacity available",
)

_QUOTA_REASONS = frozenset({
    "QUOTA_EXHAUSTED",
    "RESOURCE_EXHAUSTED",
    "RATE_LIMIT_EXCEEDED",
    "INSUFFICIENT_G1_CREDITS_BALANCE",
})
_QUOTA_MESSAGE_MARKERS: Tuple[str, ...] = ("quota", "rate limit", "resets in")


def _extract_error_signals(error_text: Optional[str]) -> Tuple[str, set[str], set[str]]:
    """提取小写正文、ErrorInfo.reason 集合和 metadata.error_number 集合。"""
    raw = str(error_text or "")
    normalized = " ".join(raw.lower().split())
    reasons: set[str] = set()
    error_numbers: set[str] = set()

    try:
        payload: Any = json.loads(raw)
    except (ValueError, TypeError):
        return normalized, reasons, error_numbers

    if not isinstance(payload, dict):
        return normalized, reasons, error_numbers

    err = payload.get("error")
    if not isinstance(err, dict):
        return normalized, reasons, error_numbers

    details = err.get("details")
    if isinstance(details, list):
        for item in details:
            if not isinstance(item, dict):
                continue
            reason = item.get("reason")
            if isinstance(reason, str) and reason.strip():
                reasons.add(reason.strip().upper())
            metadata = item.get("metadata")
            if isinstance(metadata, dict):
                err_no = metadata.get("error_number")
                if err_no is not None and str(err_no).strip():
                    error_numbers.add(str(err_no).strip())

    return normalized, reasons, error_numbers


def _contains_any(text: str, markers: Tuple[str, ...]) -> bool:
    return any(m in text for m in markers)


def classify_403(error_text: Optional[str]) -> Error403Decision:
    """对 Antigravity 403 响应进行保守分类。"""
    normalized, reasons, _ = _extract_error_signals(error_text)

    if "TOS_VIOLATION" in reasons or _contains_any(normalized, _TOS_VIOLATION_MARKERS):
        return Error403Decision("tos_violation", disable_account=True, retry_switch=True)

    if "VALIDATION_REQUIRED" in reasons or _contains_any(normalized, _VALIDATION_MARKERS):
        return Error403Decision("validation_required", disable_account=False, retry_switch=True)

    if (
        {"UNSUPPORTED_LOCATION", "LOCATION_RESTRICTED", "UNSUPPORTED_REGION"} & reasons
        or _contains_any(normalized, _LOCATION_MARKERS)
    ):
        return Error403Decision("location_restricted", disable_account=False, retry_switch=False)

    if _contains_any(normalized, _MODEL_MARKERS):
        return Error403Decision("model_not_permitted", disable_account=False, retry_switch=True)

    if _contains_any(normalized, _ACCOUNT_PERMISSION_MARKERS):
        return Error403Decision("account_permission", disable_account=True, retry_switch=True)

    return Error403Decision("unknown", disable_account=False, retry_switch=False)


def classify_503(error_text: Optional[str]) -> Error503Decision:
    """对 Antigravity 503 响应进行分类。"""
    normalized, reasons, error_numbers = _extract_error_signals(error_text)

    if (
        (reasons & _CAPACITY_REASONS)
        or (error_numbers & _CAPACITY_ERROR_NUMBERS)
        or _contains_any(normalized, _CAPACITY_MESSAGE_MARKERS)
    ):
        return Error503Decision("model_capacity", is_model_capacity=True)

    if (reasons & _QUOTA_REASONS) or _contains_any(normalized, _QUOTA_MESSAGE_MARKERS):
        return Error503Decision("quota", is_model_capacity=False)

    return Error503Decision("service_unavailable", is_model_capacity=False)
