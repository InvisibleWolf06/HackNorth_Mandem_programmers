"""Stops the Fieldbook server: closes whatever is listening on port 8501, so the next launch loads fresh code."""
import re
import subprocess

PORT = 8501
NO_WINDOW = 0x08000000

out = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True, creationflags=NO_WINDOW).stdout
pids = {m.group(1) for m in re.finditer(rf"\S+:{PORT}\s+\S+\s+LISTENING\s+(\d+)", out)}
for pid in pids:
    subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True, creationflags=NO_WINDOW)
