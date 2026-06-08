from securities.llm_client import LLMClient


def test_chat_returns_content_using_injected_fn():
    captured = {}

    def fake_create(model, messages, temperature):
        captured["model"] = model
        captured["messages"] = messages

        class _Msg:
            content = "你好回复"

        class _Choice:
            message = _Msg()

        class _Resp:
            choices = [_Choice()]

        return _Resp()

    client = LLMClient(api_key="x", model="deepseek-chat", _create_fn=fake_create)
    out = client.chat([{"role": "user", "content": "你好"}])
    assert out == "你好回复"
    assert captured["model"] == "deepseek-chat"
    assert captured["messages"][0]["content"] == "你好"
