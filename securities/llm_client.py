import os
from typing import List, Dict, Optional, Callable


class LLMClient:
    """OpenAI 兼容的大模型封装。默认连 DeepSeek，可改 base_url/model 换别家。

    测试时传 _create_fn 注入假实现，避免真实网络调用。
    """

    def __init__(self, api_key: Optional[str] = None,
                 base_url: str = "https://api.deepseek.com",
                 model: str = "deepseek-chat",
                 _create_fn: Optional[Callable] = None):
        self.model = model
        if _create_fn is not None:
            self._create = _create_fn
        else:
            from openai import OpenAI
            client = OpenAI(api_key=api_key or os.getenv("DEEPSEEK_API_KEY"),
                            base_url=base_url)

            def _real_create(model, messages, temperature):
                return client.chat.completions.create(
                    model=model, messages=messages, temperature=temperature)

            self._create = _real_create

    def chat(self, messages: List[Dict[str, str]], temperature: float = 0.3) -> str:
        resp = self._create(model=self.model, messages=messages,
                            temperature=temperature)
        return resp.choices[0].message.content
