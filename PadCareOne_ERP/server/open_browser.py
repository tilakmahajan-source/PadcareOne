"""Wait until the local PadCareOne ERP server answers, then open it in the default browser.

Used by "Start PadCareOne ERP.bat" so the browser tab is only opened after the first-run
database bootstrap has finished (which can take several seconds).
"""
import sys
import time
import urllib.request
import webbrowser

port = sys.argv[1] if len(sys.argv) > 1 else "8069"
base = "http://127.0.0.1:%s" % port
deadline = time.time() + 90
ready = False
while time.time() < deadline:
    try:
        with urllib.request.urlopen(base + "/web/version", timeout=2) as resp:
            if resp.status == 200:
                ready = True
                break
    except Exception:
        time.sleep(0.5)
if ready:
    try:
        webbrowser.open(base + "/")
    except Exception:
        pass
