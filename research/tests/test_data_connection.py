"""Studies must never be able to write, from their very first statement."""

from types import SimpleNamespace

from marketscope_research import data


def test_every_transaction_begins_read_only(monkeypatch):
    conn = SimpleNamespace(read_only=None)
    monkeypatch.setattr(data.psycopg, "connect", lambda *a, **k: conn)
    assert data.connect("postgres://synthetic").read_only is True
