"""Closing the local model (Settings > Save reloads it) must wait for a reply that is being written.

Before the lock, closing freed llama.cpp's memory while another thread was still decoding, and the
app crashed with a segmentation fault.
"""
import threading
import time

from Model import Model


class FakeLlama:
    def __init__(self):
        self.closed = False
        self.started = threading.Event()

    def create_chat_completion(self, messages, **kwargs):
        self.started.set()
        time.sleep(0.5)                       # a reply takes a while
        assert not self.closed, "the model was closed while it was writing"
        return {"choices": [{"message": {"content": "reply"}}]}

    def reset(self):
        pass

    def close(self):
        self.closed = True


def make_model():
    model = object.__new__(Model)             # skip loading a real model file
    model._lock = threading.Lock()
    model.model = FakeLlama()
    return model


def test_close_waits_for_the_reply_in_progress():
    model = make_model()
    fake = model.model
    result = {}
    writer = threading.Thread(target=lambda: result.setdefault("reply", model.generate_response("hi")))
    writer.start()
    assert fake.started.wait(2)
    model.close()                             # must block until the reply is done
    writer.join(2)
    assert result["reply"] == "reply"
    assert fake.closed
    assert model.model is None


def test_reply_after_close_is_an_error_message_not_a_crash():
    model = make_model()
    model.close()
    reply = model.generate_response("hi")
    assert reply.startswith("(RuntimeError)")
