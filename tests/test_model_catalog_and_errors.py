"""模型目录热更新、4 系模型裸名映射与 403/503 精细分类单元测试。"""

import json
from unittest.mock import AsyncMock, patch

from src.api.error_classifier import classify_403, classify_503
from src.api.utils import handle_error_with_retry
from src.converter.antigravity_fix import normalize_antigravity_request, resolve_profile
from src.model_catalog import (
    get_model_enum,
    get_model_max_output_tokens,
    update_from_fetch_models,
)


def test_model_catalog_baseline_and_hot_update():
    assert get_model_enum("gemini-4-neon-medium") == "MODEL_PLACEHOLDER_M533"
    assert get_model_max_output_tokens("gemini-4-neon-medium") == 262144
    assert get_model_max_output_tokens("claude-opus-4-6-thinking") == 64000
    # 未知模型安全回退为原模型 ID
    assert get_model_enum("gemini-9-unknown-preview") == "gemini-9-unknown-preview"
    assert get_model_max_output_tokens("gemini-9-unknown-preview") is None

    # 模拟 fetchAvailableModels 热更新新模型
    update_from_fetch_models({
        "gemini-4-test-hot": {
            "model": "MODEL_PLACEHOLDER_M999",
            "maxOutputTokens": 131072,
        }
    })
    assert get_model_enum("gemini-4-test-hot") == "MODEL_PLACEHOLDER_M999"
    assert get_model_max_output_tokens("gemini-4-test-hot") == 131072


def test_gemini4_bare_name_and_tier_mapping():
    assert resolve_profile("gemini-4-hydrogen").upstream == "gemini-4-hydrogen-high"
    assert resolve_profile("gemini-4-carbon").upstream == "gemini-4-carbon-high"
    assert resolve_profile("gemini-4-carbon-xhigh").upstream == "gemini-4-carbon-high"
    assert resolve_profile("gemini-4-neon").upstream == "gemini-4-neon-high"
    # 已有合法档位原样透传
    assert resolve_profile("gemini-4-hydrogen-xhigh").upstream == "gemini-4-hydrogen-xhigh"
    assert resolve_profile("gemini-4-neon-low").upstream == "gemini-4-neon-low"
    assert resolve_profile("gemini-4-hydrogen-sonar").upstream == "gemini-4-hydrogen-sonar"


async def test_gemini4_max_output_tokens_from_catalog():
    req = {
        "model": "gemini-4-hydrogen",
        "contents": [{"role": "user", "parts": [{"text": "hello"}]}],
    }
    normalized = await normalize_antigravity_request(req)
    assert normalized["model"] == "gemini-4-hydrogen-high"
    assert normalized["generationConfig"]["maxOutputTokens"] == 262144


def test_classify_403_variants():
    tos_body = json.dumps({
        "error": {
            "code": 403,
            "message": "This service has been disabled in this account due to a violation of Terms of Service.",
            "details": [{"reason": "TOS_VIOLATION"}],
        }
    })
    d_tos = classify_403(tos_body)
    assert d_tos.category == "tos_violation"
    assert d_tos.disable_account is True
    assert d_tos.retry_switch is True

    val_body = json.dumps({
        "error": {
            "code": 403,
            "message": "Verify your account to continue.",
            "details": [{"reason": "VALIDATION_REQUIRED"}],
        }
    })
    d_val = classify_403(val_body)
    assert d_val.category == "validation_required"
    assert d_val.disable_account is False
    assert d_val.retry_switch is True

    geo_body = json.dumps({
        "error": {
            "code": 403,
            "message": "Service is not available in your location.",
            "details": [{"reason": "UNSUPPORTED_LOCATION"}],
        }
    })
    d_geo = classify_403(geo_body)
    assert d_geo.category == "location_restricted"
    assert d_geo.disable_account is False
    assert d_geo.retry_switch is False

    d_model = classify_403('{"error":{"message":"User does not have access to model foo"}}')
    assert d_model.category == "model_not_permitted"
    assert d_model.disable_account is False
    assert d_model.retry_switch is True


def test_classify_503_variants():
    cap_body = json.dumps({
        "error": {
            "code": 503,
            "status": "UNAVAILABLE",
            "message": "No capacity available for model gemini-2.5-flash-lite on the server",
            "details": [
                {"reason": "MODEL_CAPACITY_EXHAUSTED", "metadata": {"error_number": "2010"}}
            ],
        }
    })
    d_cap = classify_503(cap_body)
    assert d_cap.category == "model_capacity"
    assert d_cap.is_model_capacity is True

    quota_body = json.dumps({
        "error": {"code": 503, "details": [{"reason": "QUOTA_EXHAUSTED"}]}
    })
    d_quota = classify_503(quota_body)
    assert d_quota.category == "quota"
    assert d_quota.is_model_capacity is False


async def test_handle_error_with_retry_protects_non_ban_403():
    with patch("src.api.utils.check_should_auto_ban", new=AsyncMock(return_value=True)), \
         patch("src.api.utils.handle_auto_ban", new=AsyncMock()) as mock_ban, \
         patch("src.api.utils.asyncio.sleep", new=AsyncMock()):
        # VALIDATION_REQUIRED: 不封号，允许换号重试
        should_retry = await handle_error_with_retry(
            403, "a@example.com", True, 0, 3, 0.0,
            error_text='{"error":{"details":[{"reason":"VALIDATION_REQUIRED"}]}}',
        )
        assert should_retry is True
        mock_ban.assert_not_awaited()

        # UNSUPPORTED_LOCATION: 不封号，不空转重试
        should_retry = await handle_error_with_retry(
            403, "a@example.com", True, 0, 3, 0.0,
            error_text='{"error":{"details":[{"reason":"UNSUPPORTED_LOCATION"}]}}',
        )
        assert should_retry is False
        mock_ban.assert_not_awaited()

        # TOS_VIOLATION: 正常触发自动封禁并换号重试
        should_retry = await handle_error_with_retry(
            403, "a@example.com", True, 0, 3, 0.0,
            error_text='{"error":{"details":[{"reason":"TOS_VIOLATION"}]}}',
        )
        assert should_retry is True
        mock_ban.assert_awaited_once_with(403, "a@example.com")
