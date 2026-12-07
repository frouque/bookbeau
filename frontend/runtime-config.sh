#!/bin/sh
# Points the app at API_BASE_URL when it is set (on Railway). Compose leaves it
# unset and mounts its own config.json instead.
if [ -n "$API_BASE_URL" ]; then
    sed -i "s#\"apiBaseUrl\": *\"[^\"]*\"#\"apiBaseUrl\": \"$API_BASE_URL\"#" /usr/share/nginx/html/assets/config.json
fi
