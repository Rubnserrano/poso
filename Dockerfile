FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt requirements-otras.txt ./
RUN pip install --no-cache-dir -q -r requirements.txt -r requirements-otras.txt
COPY poso poso
COPY web web
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 ESCUCHA=0.0.0.0 HOME=/app/datos COMO="./servidor.sh"
ENTRYPOINT ["python", "-m", "poso"]
