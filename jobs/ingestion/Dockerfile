# M6i ingestion job image. The embedding model is downloaded at build time,
# so the job needs no internet at run time (NetworkPolicy: only M5 has egress).
FROM python:3.12.8-slim AS build
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12.8-slim
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/* && useradd -m -u 10001 app
WORKDIR /app
COPY --from=build /install /usr/local
ENV FASTEMBED_CACHE_PATH=/models
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='/models')" \
 && chown -R 10001:10001 /models
COPY ingestion/ ./ingestion/
USER 10001
CMD ["python", "-m", "ingestion.ingest"]
