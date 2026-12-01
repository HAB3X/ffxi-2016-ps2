# FFXI 2016 server in Docker (issue #5). Based on phoenixbearded's ffxi-docker-slim-PS2 (GPL-3.0).
# Uses the ready-made Linux programs and database in Server/programs/linux, so nothing is compiled here.
# Build from the release folder (the one holding "Server"):  docker compose -f Docker/docker-compose.yml up -d --build
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends python3 procps ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN userdel -r ubuntu 2>/dev/null; true
# the database refuses to run as root: the server runs as its own user
RUN useradd -m -u 1000 -s /bin/bash ffxi && mkdir -p /ffxi && chown ffxi:ffxi /ffxi
COPY --chown=ffxi:ffxi Server /ffxi/Server
COPY --chown=ffxi:ffxi --chmod=755 Docker/entrypoint.sh /entrypoint.sh
COPY --chown=ffxi:ffxi Docker/webui.py /webui.py
USER ffxi
WORKDIR /ffxi/Server
RUN mkdir -p /ffxi/Server/data && python3 server_control.py included
ENTRYPOINT ["/entrypoint.sh"]
