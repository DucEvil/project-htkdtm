FROM apache/superset:6.1.0

USER root
RUN uv pip install --python /app/.venv/bin/python --no-cache psycopg2-binary==2.9.11
COPY *.py /app/viviet/
ENV SUPERSET_CONFIG_PATH=/app/viviet/superset_config.py
USER superset
