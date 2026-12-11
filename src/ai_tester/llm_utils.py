import json
import os
from typing import Any

from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_openai import ChatOpenAI


class CompatChatOpenAI(ChatOpenAI):
    """ChatOpenAI wrapper that tolerates string responses from compatible APIs."""

    def _create_chat_result(self, response: Any, generation_info: Any = None) -> ChatResult:
        if isinstance(response, str):
            content = response.strip()
            try:
                parsed = json.loads(content)
            except Exception:
                parsed = None

            if isinstance(parsed, dict):
                if "error" in parsed:
                    raise ValueError(parsed.get("error"))
                choices = parsed.get("choices")
                if isinstance(choices, list) and choices:
                    return super()._create_chat_result(parsed, generation_info)

            return ChatResult(
                generations=[
                    ChatGeneration(
                        message=AIMessage(content=content),
                        generation_info=generation_info,
                    )
                ]
            )

        return super()._create_chat_result(response, generation_info)


def extract_token_usage(message: Any) -> Any:
    """从模型返回的消息里取 token 用量，兼容新旧两种结构。

    - 新版（langchain-core 1.x）：`message.usage_metadata` 为
      {"input_tokens", "output_tokens", "total_tokens"}。
    - 旧版（0.x）：`message.response_metadata["token_usage"]` 为
      {"prompt_tokens", "completion_tokens", "total_tokens"}。

    统一返回 {"prompt_tokens", "completion_tokens", "total_tokens"}；取不到时返回 None。
    各接口和引擎上报 token_usage 都走这里，避免两套字段各写一遍。
    """
    if message is None:
        return None

    usage = getattr(message, "usage_metadata", None)
    if isinstance(usage, dict):
        try:
            prompt = int(usage.get("input_tokens") or 0)
            completion = int(usage.get("output_tokens") or 0)
            total = int(usage.get("total_tokens") or (prompt + completion))
        except (TypeError, ValueError):
            prompt = completion = total = 0
        if prompt or completion or total:
            return {"prompt_tokens": prompt, "completion_tokens": completion, "total_tokens": total}

    metadata = getattr(message, "response_metadata", None)
    if isinstance(metadata, dict):
        legacy = metadata.get("token_usage")
        if isinstance(legacy, dict) and legacy:
            return legacy

    return None


def get_prompts_dir() -> str:
    """所有提示词文件所在目录：优先 AI_TESTER_PROMPTS_DIR，否则仓库内 src/ai_tester/prompts。"""
    raw = (os.environ.get("AI_TESTER_PROMPTS_DIR") or "").strip()
    if raw:
        return os.path.abspath(raw)
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(repo_root, "src", "ai_tester", "prompts")


def create_chat_openai(**kwargs: Any) -> ChatOpenAI:
    return CompatChatOpenAI(**kwargs)
