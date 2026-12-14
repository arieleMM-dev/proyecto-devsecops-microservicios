FROM python:3.12.7-slim

WORKDIR /app
RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser
COPY app.py ./
USER appuser

EXPOSE 8003
CMD ["python", "app.py"]
