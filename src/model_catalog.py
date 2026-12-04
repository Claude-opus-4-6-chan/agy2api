"""Antigravity 模型目录静态基线与运行时热更新。

用途：
1. 为出站 labels.model_enum 提供服务端枚举名（如 MODEL_PLACEHOLDER_M533），
   未收录的新模型安全回退为模型 ID 本身；
2. 为 generationConfig.maxOutputTokens 提供模型级默认值（如 4 系 262144、Claude 4.6 64000）；
3. 每次 fetchAvailableModels 响应到达时调用 update_from_fetch_models() 热更新。
"""

from typing import Any, Dict, Optional

# model_id -> {"enum": str, "max_output_tokens": Optional[int]}
_BASELINE: Dict[str, Dict[str, Any]] = {
    "chat_20706": {"enum": "MODEL_CHAT_20706", "max_output_tokens": None},
    "chat_23310": {"enum": "MODEL_CHAT_23310", "max_output_tokens": None},
    "claude-opus-4-6-thinking": {"enum": "MODEL_PLACEHOLDER_M26", "max_output_tokens": 64000},
    "claude-sonnet-4-6": {"enum": "MODEL_PLACEHOLDER_M35", "max_output_tokens": 64000},
    "claude-opus-5-5-disabled": {"enum": "MODEL_PLACEHOLDER_M538", "max_output_tokens": 128000},
    "claude-sonnet-5-5-disabled": {"enum": "MODEL_PLACEHOLDER_M539", "max_output_tokens": 128000},
    "gemini-2.5-flash": {"enum": "MODEL_GOOGLE_GEMINI_2_5_FLASH", "max_output_tokens": 65535},
    "gemini-2.5-flash-lite": {"enum": "MODEL_GOOGLE_GEMINI_2_5_FLASH_LITE", "max_output_tokens": 65535},
    "gemini-2.5-flash-thinking": {"enum": "MODEL_GOOGLE_GEMINI_2_5_FLASH_THINKING", "max_output_tokens": 65535},
    "gemini-2.5-pro": {"enum": "MODEL_GOOGLE_GEMINI_2_5_PRO", "max_output_tokens": 65535},
    "gemini-3-flash": {"enum": "MODEL_PLACEHOLDER_M18", "max_output_tokens": 65536},
    "gemini-3-flash-agent": {"enum": "MODEL_PLACEHOLDER_M84", "max_output_tokens": 65536},
    "gemini-3.1-flash-image": {"enum": "MODEL_PLACEHOLDER_M21", "max_output_tokens": 65536},
    "gemini-3.1-flash-lite": {"enum": "MODEL_PLACEHOLDER_M50", "max_output_tokens": 65535},
    "gemini-3.5-flash-extra-low": {"enum": "MODEL_PLACEHOLDER_M187", "max_output_tokens": 65536},
    "gemini-3.5-flash-lite": {"enum": "MODEL_PLACEHOLDER_M198", "max_output_tokens": 65535},
    "gemini-3.5-flash-low": {"enum": "MODEL_PLACEHOLDER_M20", "max_output_tokens": 65536},
    "gemini-3.8-flash-high": {"enum": "MODEL_PLACEHOLDER_M318", "max_output_tokens": 65536},
    "gemini-3.8-flash-low": {"enum": "MODEL_PLACEHOLDER_M320", "max_output_tokens": 65536},
    "gemini-3.8-flash-medium": {"enum": "MODEL_PLACEHOLDER_M319", "max_output_tokens": 65536},
    "gemini-3.8-flash-tiered": {"enum": "MODEL_PLACEHOLDER_M322", "max_output_tokens": 65536},
    "gemini-4-argon-disabled": {"enum": "MODEL_PLACEHOLDER_M421", "max_output_tokens": 65536},
    "gemini-4-hydrogen-low": {"enum": "MODEL_PLACEHOLDER_M527", "max_output_tokens": 262144},
    "gemini-4-hydrogen-medium": {"enum": "MODEL_PLACEHOLDER_M526", "max_output_tokens": 262144},
    "gemini-4-hydrogen-high": {"enum": "MODEL_PLACEHOLDER_M525", "max_output_tokens": 262144},
    "gemini-4-hydrogen-xhigh": {"enum": "MODEL_PLACEHOLDER_M528", "max_output_tokens": 262144},
    "gemini-4-hydrogen-tiered-high": {"enum": "MODEL_PLACEHOLDER_M530", "max_output_tokens": 262144},
    "gemini-4-hydrogen-tiered-xhigh": {"enum": "MODEL_PLACEHOLDER_M531", "max_output_tokens": 262144},
    "gemini-4-hydrogen-sonar": {"enum": "MODEL_PLACEHOLDER_M578", "max_output_tokens": 65536},
    "gemini-4-carbon-low": {"enum": "MODEL_PLACEHOLDER_M438", "max_output_tokens": 262144},
    "gemini-4-carbon-medium": {"enum": "MODEL_PLACEHOLDER_M437", "max_output_tokens": 262144},
    "gemini-4-carbon-high": {"enum": "MODEL_PLACEHOLDER_M427", "max_output_tokens": 262144},
    "gemini-4-carbon-disabled": {"enum": "MODEL_PLACEHOLDER_M670", "max_output_tokens": 262144},
    "gemini-4-neon-low": {"enum": "MODEL_PLACEHOLDER_M534", "max_output_tokens": 262144},
    "gemini-4-neon-medium": {"enum": "MODEL_PLACEHOLDER_M533", "max_output_tokens": 262144},
    "gemini-4-neon-high": {"enum": "MODEL_PLACEHOLDER_M532", "max_output_tokens": 262144},
    "gemini-4-neon-xhigh": {"enum": "MODEL_PLACEHOLDER_M535", "max_output_tokens": 262144},
    "gemini-4-neon-disabled": {"enum": "MODEL_PLACEHOLDER_M536", "max_output_tokens": 262144},
    "gpt-oss-120b-medium": {"enum": "MODEL_OPENAI_GPT_OSS_120B_MEDIUM", "max_output_tokens": 32768},
    "tab_flash_lite_preview": {"enum": "MODEL_PLACEHOLDER_M19", "max_output_tokens": 4096},
    "tab_jump_flash_lite_preview": {"enum": "MODEL_PLACEHOLDER_M28", "max_output_tokens": 4096},
}

_catalog: Dict[str, Dict[str, Any]] = {k: dict(v) for k, v in _BASELINE.items()}


def update_from_fetch_models(raw_models: Any) -> None:
    """从 fetchAvailableModels 响应的 models 字典热更新枚举与 maxOutputTokens。"""
    if not isinstance(raw_models, dict):
        return
    for model_id, info in raw_models.items():
        if not isinstance(model_id, str) or not isinstance(info, dict):
            continue
        entry = _catalog.setdefault(model_id, {})
        enum_name = info.get("model")
        if isinstance(enum_name, str) and enum_name:
            entry["enum"] = enum_name
        max_out = info.get("maxOutputTokens")
        if max_out is not None:
            try:
                entry["max_output_tokens"] = int(max_out)
            except (TypeError, ValueError):
                pass


def get_model_enum(model_id: str) -> str:
    """返回服务端枚举名；未收录模型安全回退为原模型 ID。"""
    if not model_id:
        return model_id
    entry = _catalog.get(model_id)
    if entry and entry.get("enum"):
        return entry["enum"]
    return model_id


def get_model_max_output_tokens(model_id: str) -> Optional[int]:
    """返回模型目录声明的 maxOutputTokens；未知模型返回 None。"""
    if not model_id:
        return None
    entry = _catalog.get(model_id)
    if not entry:
        return None
    val = entry.get("max_output_tokens")
    return val if isinstance(val, int) and val > 0 else None
