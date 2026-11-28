#!/bin/sh
# API address is set at runtime (M1 must-have), never baked into the image.
echo "window.APP_CONFIG = { API_BASE: \"${API_BASE:-/api}\" };" > /usr/share/nginx/html/config.js
