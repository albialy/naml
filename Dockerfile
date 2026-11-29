FROM node:20-slim AS frontend
WORKDIR /app
COPY package*.json ./
RUN npm install
COPY . .
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-ara tesseract-ocr-eng && rm -rf /var/lib/apt/lists/*
COPY agent_system/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
COPY --from=frontend /app/dist ./dist
EXPOSE 8000
ENV NAML_DATA_DIR=/app/data
VOLUME ["/app/data"]
CMD ["sh", "-c", "uvicorn agent_system.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
