# One image for the provider, the pipeline and the API.
FROM python:3.13-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PITCHEDGE_ARTIFACTS=/data

# LightGBM needs OpenMP at run time.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && apt-get clean

COPY pyproject.toml README.md alembic.ini ./
COPY src ./src
# CPU-only PyTorch keeps the image small.
RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu .

RUN useradd --create-home app && mkdir -p /data && chown app /data
USER app
EXPOSE 8100 8200
CMD ["pitchedge", "serve"]
