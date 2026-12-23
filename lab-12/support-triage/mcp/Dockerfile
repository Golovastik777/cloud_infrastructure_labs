# Два готовых MCP-сервера и мост. Сами серверы общаются через stdin/stdout, а n8n подключается по HTTP:
# supergateway превращает одно в другое.
FROM node:24.24.0-trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends git python3 python3-venv \
 && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /opt/git-mcp \
 && /opt/git-mcp/bin/pip install --no-cache-dir --retries 10 --timeout 60 mcp-server-git==2026.12.18
RUN npm install -g --no-fund --no-audit --fetch-retries 5 \
      supergateway@4.5.0 @modelcontextprotocol/server-filesystem@2.5.0 \
 && git config --system --add safe.directory '*'
USER node
ENTRYPOINT ["supergateway", "--outputTransport", "streamableHttp", "--port", "8000", "--healthEndpoint", "/healthz"]
