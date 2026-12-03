"""起動スクリプト。127.0.0.1 のみで待ち受ける（V-08）。"""
import sys

from bizcast.app import Scheduler, create_app
from bizcast.config import Config
from bizcast.server import make_server

port = int(sys.argv[1]) if len(sys.argv) > 1 else None
app = create_app(Config.from_env(port))
sched = Scheduler(app.config, app.log, app.clock)
srv = make_server(app)
sched.start()
print(f"listening on {srv.server_address[0]}:{srv.server_address[1]}", flush=True)
try:
    srv.serve_forever()
finally:
    sched.stop()
    srv.server_close()
    app.close()
