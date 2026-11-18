"""Start all four processes (3 ministry services + gateway) for the demo.
    python run_all.py        -> http://127.0.0.1:5000"""
import threading

from werkzeug.serving import make_server

from gateway.app import create_app as gateway_app
from services.commerce.app import create_app as commerce_app
from services.home_affairs.app import create_app as ha_app
from services.police.app import create_app as police_app


def start(app, port):
    server = make_server("127.0.0.1", port, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def start_all(ports=(5001, 5002, 5003, 5000), audit_db=":memory:"):
    ha_p, pol_p, com_p, gw_p = ports
    servers = [start(ha_app(), ha_p), start(police_app(), pol_p), start(commerce_app(), com_p)]
    gw = gateway_app({"HA_URL": f"http://127.0.0.1:{ha_p}", "POLICE_URL": f"http://127.0.0.1:{pol_p}",
                      "COMMERCE_URL": f"http://127.0.0.1:{com_p}", "AUDIT_DB": audit_db})
    servers.append(start(gw, gw_p))
    return servers


if __name__ == "__main__":
    import time
    start_all(audit_db="audit.db")
    print("Home Affairs :5001 | Police :5002 | Commerce :5003 | Gateway + web client http://127.0.0.1:5000")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
