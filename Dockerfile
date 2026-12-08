FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=8000 FITCHECK_LIVE_LOOKUP=0
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY lookup.py server.py ./
RUN useradd --create-home appuser
USER appuser
EXPOSE 8000
CMD ["python", "server.py"]
