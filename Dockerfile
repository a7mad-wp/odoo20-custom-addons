FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

COPY odoo20.deb /tmp/odoo20.deb

RUN apt-get update && \
    apt-get install -y /tmp/odoo20.deb && \
    rm -f /tmp/odoo20.deb && \
    rm -rf /var/lib/apt/lists/*

RUN apt-get update && \
    apt-get install -y --no-install-recommends python3-pip && \
    pip3 install --no-cache-dir --break-system-packages debugpy && \
    rm -rf /var/lib/apt/lists/*

USER odoo
EXPOSE 8069 5678
CMD ["odoo", "-c", "/etc/odoo/odoo.conf"]
