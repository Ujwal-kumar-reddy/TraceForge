FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home forge && mkdir data && chown forge data
COPY backend backend
COPY frontend/dist frontend/dist
COPY sample.log .
USER forge
EXPOSE 8000
CMD ["python","-m","uvicorn","backend.main:app","--host","0.0.0.0","--port","8000"]
