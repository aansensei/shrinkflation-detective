FROM apache/spark:3.5.3-python3
USER root
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_PYTHON_INSTALL_DIR=/opt/python
RUN uv python install 3.11 && uv venv --python 3.11 /opt/venv
WORKDIR /opt/app
COPY pyproject.toml README.md ./
COPY services ./services
COPY scripts ./scripts
RUN uv pip install --python /opt/venv/bin/python -e . -r services/streaming/requirements.txt
RUN mkdir -p /opt/checkpoints /tmp/ivy /opt/app/data/synthetic \
    && chown -R 185:0 /opt/checkpoints /tmp/ivy /opt/app/data
ENV PATH="/opt/venv/bin:${PATH}" \
    PYSPARK_PYTHON=/opt/venv/bin/python \
    PYSPARK_DRIVER_PYTHON=/opt/venv/bin/python
USER 185
