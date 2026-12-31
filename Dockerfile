# NEXIS public app on Google Cloud Run.
# Cloud Build builds this from the deploy branch (main's code + fresh data) after every daily update.
# No keys in here: the app runs in stored answers only mode (NEXIS_CLOUD=1).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    NEXIS_CLOUD=1

# libgomp1: small system library that faiss and scikit-learn use for parallel math
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
# Install packages first, so a data only change reuses this cached layer and builds faster
COPY src/requirements.txt src/requirements.txt
RUN pip install -r src/requirements.txt

COPY . .

# Cloud Run gives the port in $PORT (8080 by default)
CMD ["sh", "-c", "streamlit run src/app.py --server.port=${PORT:-8080} --server.address=0.0.0.0 --server.headless=true --browser.gatherUsageStats=false"]
