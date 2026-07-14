FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates openssh-client rsync \
    && groupadd --gid 1000 app \
    && useradd --uid 1000 --gid 1000 --create-home --shell /usr/sbin/nologin app \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md /app/
COPY app /app/app
COPY importer /app/importer
COPY joplin /app/joplin
COPY main.py /app/main.py

RUN pip install --no-cache-dir .

# Install rm2pdf from upstream source and the combined forked rmrl branch for PDF-backed documents.
RUN apt-get update \
    && apt-get install -y --no-install-recommends golang-go git \
    && GOBIN=/usr/local/bin go install github.com/rorycl/rm2pdf@v0.1.7 \
    && pip install --no-cache-dir "git+https://github.com/joshua-nord/rmrl.git@remarkable-pipeline" \
    && pip install --no-cache-dir "svglib<1.6" \
    && apt-get purge -y --auto-remove golang-go git \
    && rm -rf /var/lib/apt/lists/*

CMD ["remarkable-joplin-pipeline"]
