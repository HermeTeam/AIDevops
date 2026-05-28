#!/bin/sh
set -e

if [ "${SMART_MCP_USE_MONGODB}" = "true" ] && [ -n "${SMART_MCP_MONGODB_URI}" ]; then
    echo "Waiting for MongoDB..."
    python -c "
import time, os
from pymongo import MongoClient
uri = os.environ.get('SMART_MCP_MONGODB_URI', 'mongodb://localhost:27017')
for i in range(30):
    try:
        MongoClient(uri, serverSelectionTimeoutMS=2000).server_info()
        print(f'MongoDB ready: {uri}')
        break
    except Exception:
        time.sleep(2)
else:
    print('WARNING: MongoDB not reachable, proceeding with in-memory fallback')
"
fi

exec python -m uvicorn smart_mcp_control_plane.main:app \
    --host 0.0.0.0 \
    --port 8000 \
    --workers "${SMART_MCP_WORKERS:-4}" \
    --log-level "${SMART_MCP_LOG_LEVEL:-info}"
