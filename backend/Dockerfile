# MedScan backend image: the website API and the MCP server for agents, in one.
#
# On AWS Lambda the Lambda Web Adapter (copied in below) turns Lambda
# invocations into plain HTTP requests to uvicorn; anywhere else it does nothing.
#
#   docker build -t medscan-api backend
#   docker run -p 8080:8080 --env-file backend/.env -e MEDSCAN_ALLOW_ANONYMOUS=1 medscan-api
#
# Secrets (Supabase key, API keys) are passed as environment variables at run
# time. .dockerignore only lets the files listed there into the build, so a
# local .env can never end up inside the image.

FROM public.ecr.aws/docker/library/python:3.12-slim

ARG WITH_OCR=1

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    # Lambda's filesystem is read-only except /tmp.
    HOME=/tmp \
    TORCH_HOME=/tmp/torch \
    MPLCONFIGDIR=/tmp \
    MEDSCAN_EASYOCR_DIR=/opt/easyocr \
    PORT=8080 \
    # Lambda Web Adapter settings
    AWS_LWA_PORT=8080 \
    AWS_LWA_READINESS_CHECK_PATH=/health \
    AWS_LWA_INVOKE_MODE=buffered

WORKDIR /app

# CPU-only PyTorch first: otherwise EasyOCR pulls ~2.5 GB of CUDA libraries.
# EasyOCR's models are downloaded now and baked in, so nothing downloads at runtime.
COPY requirements.txt requirements-mcp.txt ./
RUN if [ "$WITH_OCR" = "1" ]; then \
      apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 libgl1 \
      && rm -rf /var/lib/apt/lists/* \
      && pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu \
      && pip install -r requirements.txt -r requirements-mcp.txt \
      && mkdir -p /opt/easyocr/user_network \
      && python -c "import easyocr; easyocr.Reader(['en'], gpu=False, model_storage_directory='/opt/easyocr', user_network_directory='/opt/easyocr/user_network', download_enabled=True)" \
      && chmod -R a+rX /opt/easyocr ; \
    else \
      grep -v '^easyocr' requirements.txt > /tmp/req.txt \
      && pip install -r /tmp/req.txt -r requirements-mcp.txt ; \
    fi

COPY medscan_core ./medscan_core
COPY medscan_mcp ./medscan_mcp
COPY main.py supabase_db.py serve.py train_symptom_model.py ./

# Train the symptom model here, with exactly the scikit-learn in this image
# (a few seconds), instead of trusting a .pkl made on someone's laptop.
RUN python train_symptom_model.py && chmod a+r symptom_model.pkl

COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:1.1.0 /lambda-adapter /opt/extensions/lambda-adapter

# Fail the build if either app can't start or the MCP tools don't register.
RUN SUPABASE_URL=https://build.supabase.co SUPABASE_SERVICE_KEY=sb_secret_build MEDSCAN_ALLOW_ANONYMOUS=1 \
    python -c "import asyncio, serve; from medscan_mcp.server import mcp; print(sorted(t.name for t in asyncio.run(mcp.list_tools())))"

USER 1000
EXPOSE 8080
CMD ["python", "-m", "uvicorn", "serve:app", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]
