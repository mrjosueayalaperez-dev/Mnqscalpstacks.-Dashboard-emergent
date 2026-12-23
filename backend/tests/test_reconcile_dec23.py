import pathlib
ROOT=pathlib.Path(__file__).resolve().parents[2]
def test_host_daily_600_not_300():
 t=(ROOT/'stage1/host_agent/host_agent.py').read_text()
 assert 'daily_loss_limit_dollars: float = 600.00' in t
 assert 'daily loss limit must be exactly 600' in t
def test_deployment_endpoint_honest():
 t=(ROOT/'backend/server.py').read_text()
 assert '/deployment' in t and 'RENDER_GIT_COMMIT' in t
 assert '"live_cme":False' in t and '"daily_max_loss":-600' in t
 assert '"compiled":False' in t  # AddOn not compiled - never claim
if __name__=='__main__':
 test_host_daily_600_not_300(); test_deployment_endpoint_honest(); print('2/2')
