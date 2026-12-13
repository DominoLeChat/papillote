FROM python:3.12-slim
ARG ENABLE_AI=true

LABEL org.opencontainers.image.source="https://github.com/DominoLeChat/papillote" \
      org.opencontainers.image.description="Papillote : recettes et images sur imprimantes thermiques"

RUN apt-get update && apt-get install -y --no-install-recommends \
        cups-client libglib2.0-0 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# Détourage IA optionnel (ajoute ~800 Mo à l'image)
RUN if [ "$ENABLE_AI" = "true" ]; then \
        pip install --no-cache-dir rembg onnxruntime; fi

WORKDIR /app
COPY app.py dither.py tickets.py ./
COPY plugins ./plugins
COPY recettes ./recettes
COPY templates ./templates
COPY static ./static
COPY logos ./logos
COPY tpl ./tpl

ENV DATA_DIR=/data PORT=8080 PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8080
HEALTHCHECK --interval=1m --timeout=5s CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8080\")}/api/recettes/facettes',timeout=4)"
CMD ["python", "app.py"]
