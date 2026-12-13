FROM python:3.12-slim
ARG ENABLE_AI=true

RUN apt-get update && apt-get install -y --no-install-recommends \
        cups-client libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir flask pillow waitress pyserial \
        "qrcode[pil]" numpy opencv-python-headless

# Détourage IA optionnel (ajoute ~800 Mo à l'image)
RUN if [ "$ENABLE_AI" = "true" ]; then \
        pip install --no-cache-dir rembg onnxruntime; fi

WORKDIR /app
COPY app.py dither.py tickets.py ./
COPY plugins ./plugins
COPY templates ./templates
COPY logos ./logos

CMD ["python", "app.py"]
