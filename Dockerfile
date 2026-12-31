FROM python:3.11-slim-bookworm
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt requirements-search.txt ./
ARG SEARCH=0
RUN --mount=type=bind,source=vendor,target=/deps,ro \
    set -eu; cache="/deps/linux-$(uname -m)"; \
    if [ "$SEARCH" = 1 ]; then cache="$cache-search"; fi; \
    if [ -d "$cache/fastapi" ]; then cp -R "$cache/." /usr/local/lib/python3.11/site-packages/; \
    elif [ "$SEARCH" = 1 ]; then pip install --timeout 180 --no-cache-dir -r requirements.txt -r requirements-search.txt; \
    else pip install --timeout 180 --no-cache-dir -r requirements.txt; fi; \
    if [ "$SEARCH" = 1 ]; then python -c "import pymilvus,onnxruntime,tokenizers"; fi; \
    python -c "import fastapi,jieba,rank_bm25,redis,pymysql,sqlalchemy,openpyxl,pypdf"
COPY app ./app
COPY docs/results/policy-lifecycle.json ./docs/results/policy-lifecycle.json
COPY examples ./examples
RUN mkdir -p .local && chown 65534 .local
USER 65534
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
