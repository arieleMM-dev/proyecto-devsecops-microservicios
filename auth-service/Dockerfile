FROM python:3.12.7-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser
COPY app.py ./
USER appuser

EXPOSE 8001
CMD ["python", "app.py"]
