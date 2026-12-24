# Image reproductible SANS GPU : tests, --export, --fusionner, --extraction-native, --controle-pdf, relectures vers un LM Studio de l'hôte.
# LM Studio reste sur ta machine : dans le conteneur, passe --url http://host.docker.internal:1234
# (Docker Desktop ; dans LM Studio, activer « Serve on Local Network » pour qu'il écoute hors de localhost).
# Les PDF ne sont jamais copiés dans l'image : monte-les (voir docs/DEVOPS_MLOPS.md).
FROM python:3.13-slim

ENV PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-fra tesseract-ocr-ara libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

ENTRYPOINT ["python", "extraire_prenoms_llm.py"]
CMD ["--cli"]
