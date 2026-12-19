FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY __init__.py /app/cloud_core/__init__.py
COPY server.py /app/cloud_core/server.py

ENV ULTRON_CLOUD_PORT=8800
EXPOSE 8800

CMD ["uvicorn", "cloud_core.server:app", "--host", "0.0.0.0", "--port", "8800"]
