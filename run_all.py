"""Start all four processes (3 ministry services + gateway) for the demo.
    python run_all.py                 -> http://127.0.0.1:5000   (data kept in ./data/*.db and audit.db)
    python run_all.py --reset         -> delete the databases first (re-seeds fresh demo data)
For real separation use docker compose (one container per ministry) - see docker-compose.yml."""
import os
import threading

from werkzeug.serving import make_server

from gateway.app import create_app as gateway_app
from services.commerce.app import create_app as commerce_app
from services.home_affairs.app import create_app as ha_app
from services.police.app import create_app as police_app


def start(app, port, host="127.0.0.1"):
    server = make_server(host, port, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def start_all(ports=(5001, 5002, 5003, 5000), audit_db=":memory:", gateway_host="127.0.0.1",
              data_dir=None, **gateway_cfg):
    """data_dir=None keeps every ministry database in memory (used by the tests); otherwise each ministry
    gets its own SQLite file inside data_dir."""
    ha_p, pol_p, com_p, gw_p = ports

    def db(name):
        return ":memory:" if data_dir is None else os.path.join(data_dir, name)

    servers = [start(ha_app(db("home_affairs.db")), ha_p), start(police_app(db("police.db")), pol_p),
               start(commerce_app(db("commerce.db")), com_p)]
    gw = gateway_app({"HA_URL": f"http://127.0.0.1:{ha_p}", "POLICE_URL": f"http://127.0.0.1:{pol_p}",
                      "COMMERCE_URL": f"http://127.0.0.1:{com_p}", "AUDIT_DB": audit_db,
                      "USERS_DB": db("users.db"), **gateway_cfg})
    servers.append(start(gw, gw_p, gateway_host))
    return servers


if __name__ == "__main__":
    import glob
    import sys
    import time
    host = sys.argv[sys.argv.index("--host") + 1] if "--host" in sys.argv else "127.0.0.1"
    if "--reset" in sys.argv:
        for f in glob.glob("data/*.db*") + glob.glob("audit.db*"):
            os.remove(f)
    start_all(audit_db=os.getenv("AUDIT_DB", "audit.db"), gateway_host=host, data_dir=os.getenv("DATA_DIR", "data"))
    print("Home Affairs :5001 | Police :5002 | Commerce :5003 | Gateway + web client http://127.0.0.1:5000")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
