FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive

RUN dpkg --add-architecture i386 \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
      bash \
      python3 \
      util-linux \
      passwd \
      ca-certificates \
      curl \
      unzip \
      p7zip-full \
      libc6-i386 \
      libdbus-1-3:i386 \
      libunwind8:i386 \
      libatomic1:i386 \
      libfreetype6:i386 \
      libsdl2-2.0-0:i386 \
      libsdl2-ttf-2.0-0:i386 \
      libstdc++6:i386 \
      libgl1:i386 \
    && rm -rf /var/lib/apt/lists/*

COPY start.sh /start.sh
COPY webadmin-theme.py /opt/webadmin-theme.py
COPY webadmin-config.py /opt/webadmin-config.py
COPY server-supervisor.py /opt/server-supervisor.py

RUN python3 -m py_compile /opt/server-supervisor.py && chmod +x /start.sh && python3 /opt/webadmin-theme.py --help >/dev/null && python3 /opt/webadmin-config.py --help >/dev/null

EXPOSE 7777/udp 7778/udp 7779/udp 6665/udp 5080/tcp 5081/tcp

WORKDIR /server

CMD ["/start.sh"]
