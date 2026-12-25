"""Sin inferencia ni solicitudes externas."""
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rsm_core import chat

with patch.object(chat, "request") as send:
    tags = {"models": [{"name":"demo"}, {"name":"demo:cloud"}, {"name":"otro","remote_host":"externo"}]}
    send.return_value = tags
    assert chat.models() == ["demo"]
    p = dict(model="demo", messages=[dict(role="user", content="prueba")], key="test")
    send.side_effect = [tags, {"message":{"content":"local"}}]
    assert chat.reply(dict(p, provider="local")) == "local"
    assert "test" not in str(send.call_args)
    send.side_effect = None
    send.return_value = {"output":[{"type":"message","content":[{"type":"output_text","text":"ok"}]}]}
    assert chat.reply(dict(p, provider="openai")) == "ok"
    assert send.call_args.args[2]["store"] is False
    send.return_value = {"content":[{"type":"text","text":"ok"}]}
    assert chat.reply(dict(p, provider="claude")) == "ok"
    assert send.call_args.args[1] == "/v1/messages"
    send.return_value = {"choices":[{"message":{"content":"ok-nvidia"}}]}
    assert chat.reply(dict(p, provider="nvidia")) == "ok-nvidia"
    assert send.call_args.args[1] == "/v1/chat/completions"
    assert send.call_args.args[3]["Authorization"] == "Bearer test"
    send.return_value = {"candidates":[{"content":{"parts":[{"text":"ok-gemini"}]}}]}
    assert chat.reply(dict(p, provider="gemini", model="gemini-2.5-flash")) == "ok-gemini"
    assert send.call_args.args[1] == "/v1beta/models/gemini-2.5-flash:generateContent"
    assert send.call_args.args[3]["x-goog-api-key"] == "test"
    send.reset_mock()
    try:
        chat.reply(dict(p, provider="other"))
        raise AssertionError()
    except ValueError:
        send.assert_not_called()
print("OK Ollama, OpenAI, Claude, NVIDIA y Gemini simulados")
