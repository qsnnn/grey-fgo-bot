FROM python:3.13-slim-bookworm AS statpython
FROM node:24-bookworm-slim AS node
FROM eclipse-temurin:21-jre-jammy AS java
FROM python:3.12-slim-bookworm
ARG DEBIAN_MIRROR=http://deb.debian.org
ARG PIP_INDEX_URL=https://pypi.org/simple
COPY --from=statpython /usr/local /opt/python313
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=java /opt/java/openjdk /opt/java/openjdk
ENV LD_LIBRARY_PATH=/opt/python313/lib JAVA_HOME=/opt/java/openjdk PIP_INDEX_URL=${PIP_INDEX_URL} \
    PATH=/opt/java/openjdk/bin:/usr/local/bin:/usr/bin:/bin \
    PYTHONUTF8=1 PYTHONUNBUFFERED=1 TZ=Asia/Shanghai \
    FOOD_FGO_ROOT=/app FOOD_FGO_NODE=/usr/local/bin/node \
    FGO_SOURCE_ROOT=/app/vendor/fgo-stat-exporter \
    FGO_RESOURCE_ROOT=/app/vendor/fgo-resources \
    FGO_STAT_PYTHON=/opt/stat-venv/bin/python \
    FGO_PROTOCOL_FILE=/app/data/protocol/game-protocol.json \
    FGO_CREDENTIAL_KEY_FILE=/run/secrets/state.key \
    PLAYWRIGHT_BROWSERS_PATH=/opt/playwright
RUN sed -i "s#http://deb.debian.org#${DEBIAN_MIRROR}#g" /etc/apt/sources.list.d/debian.sources \
    && apt-get -o Acquire::Retries=3 -o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30 update \
    && apt-get install -y --no-install-recommends fonts-noto-cjk fonts-dejavu-core ca-certificates libstdc++6 libatomic1 libgomp1 ffmpeg tini \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY app/linux/requirements-bot.txt /tmp/requirements-bot.txt
COPY app/linux/requirements-stat.txt /tmp/requirements-stat.txt
RUN python -m pip install --no-cache-dir -r /tmp/requirements-bot.txt
RUN /opt/python313/bin/python3.13 -m venv /opt/stat-venv \
    && /opt/stat-venv/bin/python -m pip install --no-cache-dir -r /tmp/requirements-stat.txt
RUN apt-get -o Acquire::Retries=3 -o Acquire::https::Timeout=30 update \
    && apt-get install -y --no-install-recommends chromium \
    && rm -rf /var/lib/apt/lists/*
ENV FGO_BROWSER_EXECUTABLE=/usr/bin/chromium \
    PATH=/opt/java/openjdk/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
COPY app/linux/requirements-jp.txt /tmp/requirements-jp.txt
RUN python -m pip install --no-cache-dir -r /tmp/requirements-jp.txt
COPY app/ /app/
COPY vendor/ /app/vendor/
RUN /opt/stat-venv/bin/python -m pip install --no-cache-dir --no-deps /app/vendor/fgo-stat-exporter \
    && python /app/linux/patch_framework.py \
    && /usr/sbin/useradd --uid 10001 --create-home qsfgobot \
    && mkdir -p /app/data /test-results /opt/playwright \
    && chown -R 10001:10001 /app /opt/playwright /test-results
USER 10001:10001
ENTRYPOINT ["/usr/bin/tini","--","python","/app/linux/launch.py"]
CMD ["verify"]
