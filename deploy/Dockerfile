# Untested template - review before use. One worker + threads keeps the in-memory rate limiter exact.
FROM python:3.12-slim
RUN pip install --no-cache-dir gunicorn==22.0.0 && useradd -r -u 10001 suffer && mkdir -p /data && chown suffer /data
WORKDIR /app
COPY suffer_cloud /app/suffer_cloud
USER suffer
ENV SUFFER_CLOUD_DATA_DIR=/data SUFFER_CLOUD_REQUIRE_HTTPS=1 SUFFER_CLOUD_TRUST_PROXY=1
VOLUME /data
EXPOSE 8787
CMD ["gunicorn", "-w", "1", "--threads", "8", "--timeout", "300", "-b", "0.0.0.0:8787", "suffer_cloud.app:create_app()"]
