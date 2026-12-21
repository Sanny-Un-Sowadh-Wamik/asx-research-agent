FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv && uv sync --frozen --no-dev --python 3.12
COPY src ./src
COPY web ./web
ENV PYTHONPATH=/app/src ASXAGENT_DOCS=/data/raw
EXPOSE 8005
# documents are mounted, not baked in: docker run -v $PWD/data:/data -p 8005:8005 ...
CMD ["uv", "run", "uvicorn", "asxagent.server:app", "--host", "0.0.0.0", "--port", "8005"]
