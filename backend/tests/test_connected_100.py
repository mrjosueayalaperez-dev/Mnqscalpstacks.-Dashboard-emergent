import pathlib
src=pathlib.Path(__file__).parent.parent
def test_status_executions_bounded():
    s=(src/'paper_bridge.py').read_text()
    assert 'ORDER BY created_ts DESC LIMIT 50' in s
    assert 'executions_total' in s
def test_paper_connection_truthful():
    s=(src/'server.py').read_text()
    assert 'PAPER_ARMED' in s and 'broker_status' in s
    assert '"CONNECTED" if (ati.ati_enabled()' not in s
def test_ati_still_hard_disabled():
    s=(src/'ati.py').read_text()
    assert 'hard-disabled' in s
