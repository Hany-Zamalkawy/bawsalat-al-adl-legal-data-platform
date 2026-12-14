FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements_api.txt ./
RUN pip install --no-cache-dir -r requirements_api.txt

COPY config.py models.py text_utils.py law_data_quality.py db_loader.py schema.sql ./
COPY pipeline ./pipeline
COPY migrations ./migrations
COPY Datasets ./Datasets
COPY api ./api

EXPOSE 8000

CMD ["sh", "-c", "python -m api.migrate && python -m api.import_seed && uvicorn api.main:app --host 0.0.0.0 --port 8000"]
