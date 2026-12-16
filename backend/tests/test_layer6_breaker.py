import pytest

from app import gnani


class Boom:
    status_code = 500

    def raise_for_status(self):
        raise RuntimeError("500")


class Ok:
    status_code = 200

    def raise_for_status(self):
        pass

    def json(self):
        return {"choices": [{"message": {"content": "hi"}}]}


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    gnani.breaker_reset()
    gnani.stats["llm_fallbacks"] = 0
    monkeypatch.setattr(gnani.config, "LLM_KEY", "k")
    yield
    gnani.breaker_reset()


def test_breaker_opens_then_fails_fast_then_recovers(monkeypatch):
    calls = []
    resp = [Boom()]
    monkeypatch.setattr(gnani, "_post", lambda *a, **k: (calls.append(1), resp[0])[1])
    for _ in range(gnani.BREAKER_FAILS):
        with pytest.raises(RuntimeError):
            gnani.chat([{"role": "user", "content": "x"}])
    n = len(calls)
    with pytest.raises(gnani.CircuitOpen):  # open: no network call
        gnani.chat([])
    assert len(calls) == n
    # cooldown passes, upstream is healthy again
    gnani.breaker["opened_at"] -= gnani.BREAKER_COOLDOWN + 1
    resp[0] = Ok()
    assert gnani.chat([])["content"] == "hi"
    assert gnani.breaker == {"fails": 0, "opened_at": None}
    assert gnani.stats["llm_fallbacks"] == gnani.BREAKER_FAILS + 1


def test_success_resets_failure_count(monkeypatch):
    seq = iter([Boom(), Boom(), Ok(), Boom(), Boom()])
    monkeypatch.setattr(gnani, "_post", lambda *a, **k: next(seq))
    for good in (False, False, True, False, False):
        if good:
            gnani.chat([])
        else:
            with pytest.raises(RuntimeError):
                gnani.chat([])
    assert gnani.breaker["opened_at"] is None


def test_agent_falls_back_to_rules_when_open(monkeypatch):
    from app import agents
    gnani.breaker.update(fails=3, opened_at=__import__("time").time())
    r = agents.intake("2 kg rice")
    assert r["via"] == "rules"
