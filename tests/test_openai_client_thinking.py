"""Thinking models must not spend the whole reply budget reasoning and return an empty note."""
import asyncio
import threading

import httpx
import pytest

from utils.network import openai_client
from utils.network.base import NetworkConfig
from utils.network.openai_client import OpenAIClient


def _client(host):
    return OpenAIClient(NetworkConfig(host=host, api_key="k", verify_ssl=False))


def _reply(content, finish="stop"):
    return {"choices": [{"message": {"content": content}, "finish_reason": finish}]}


def _run(client, sent, responder):
    async def fake_send(endpoint, payload):
        sent.append(dict(payload))
        return responder(payload)

    client._send = fake_send
    return client.send_chat_completion_sync("Note please", "gemma4:12b", threading.Event())


@pytest.fixture(autouse=True)
def _fresh_hosts():
    openai_client._hosts_without_skip_thinking.clear()
    yield
    openai_client._hosts_without_skip_thinking.clear()


def test_requests_skip_thinking_and_allow_a_full_note():
    sent = []
    assert _run(_client("https://a/v1"), sent, lambda p: _reply("S: cough")) == "S: cough"
    assert sent[0]["reasoning_effort"] == "none"
    assert sent[0]["max_tokens"] == 4000


def test_a_server_that_refuses_the_option_is_asked_again_without_it():
    sent = []

    def responder(payload):
        if "reasoning_effort" in payload:
            request = httpx.Request("POST", "https://b/v1/chat/completions")
            raise httpx.HTTPStatusError("bad", request=request, response=httpx.Response(400, request=request))
        return _reply("S: cough")

    client = _client("https://b/v1")
    assert _run(client, sent, responder) == "S: cough"
    assert len(sent) == 2 and "reasoning_effort" not in sent[1]
    # Remembered: the next request goes straight through without it
    sent.clear()
    assert _run(_client("https://b/v1"), sent, responder) == "S: cough"
    assert len(sent) == 1


def test_other_server_errors_are_not_retried():
    sent = []

    def responder(payload):
        request = httpx.Request("POST", "https://c/v1/chat/completions")
        raise httpx.HTTPStatusError("no", request=request, response=httpx.Response(401, request=request))

    assert _run(_client("https://c/v1"), sent, responder).startswith("Error: ")
    assert len(sent) == 1


def test_an_empty_reply_cut_off_by_the_limit_explains_itself():
    result = _run(_client("https://d/v1"), [], lambda p: _reply("", finish="length"))
    assert result.startswith("Error: ") and "length limit" in result
