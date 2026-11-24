FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml /app/
COPY requirements.txt /app/
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY backend/src /app/backend/src
COPY alembic.ini /app/
RUN python -m pip install --no-cache-dir --no-deps .

EXPOSE 8000
CMD ["uvicorn", "insightagent.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
