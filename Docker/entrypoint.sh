#!/bin/bash
# Starts the FFXI 2016 server and its web page, and stops the server cleanly when the container stops.
set -e
SC="python3 /ffxi/Server/server_control.py"
cd /ffxi/Server
[ -n "$SERVER_NAME" ]    && { $SC name "$SERVER_NAME"       || echo "warning: could not set the server name"; }
[ -n "$SERVER_WELCOME" ] && { $SC welcome "$SERVER_WELCOME" || echo "warning: could not set the welcome message"; }
[ -n "$SERVER_ADDRESS" ] && { $SC address "$SERVER_ADDRESS" || echo "warning: could not set the internet address"; }
stop() { echo "Stopping the server..."; $SC stop || true; exit 0; }
trap stop TERM INT
if [ -n "$WEBUI_PASSWORD" ]; then python3 /webui.py & else echo "WEBUI_PASSWORD is not set: the web page stays off."; fi
$SC start
echo "Server started."
while true; do sleep 3600 & wait $!; done
