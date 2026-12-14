# Piloto 001 — implementado por Aladín (F6). Sin secretos en la imagen.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini .
COPY scripts/entrypoint.sh ./entrypoint.sh
RUN chmod +x entrypoint.sh
USER nobody
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python3 -c "import urllib.request;urllib.request.urlopen('http://localhost:8000/health', timeout=4)"
ENTRYPOINT ["./entrypoint.sh"]
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
