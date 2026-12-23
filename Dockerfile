# The trial's machines (TRIAL.md): the released nfltr and nfltr-relay, from
# the installer anyone uses. NFLTR_VERSION pins a release (default: the latest).
FROM python:3-slim
ARG NFLTR_VERSION=
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends ca-certificates curl openssh-client >/dev/null \
	&& rm -rf /var/lib/apt/lists/*
RUN curl -fsSL https://nfltr.xyz/install.sh | NFLTR_VERSION="${NFLTR_VERSION}" NFLTR_INSTALL_DIR=/usr/local/bin sh -s -- --with relay
COPY service-manager.sh /usr/local/bin/systemctl
RUN ln -s systemctl /usr/local/bin/loginctl && useradd --create-home --home-dir /home/nfltr nfltr
USER nfltr
WORKDIR /home/nfltr
ENV HOME=/home/nfltr NFLTR_CONFIG=/home/nfltr/.config/nfltr/nfltr.json
RUN mkdir -p -m 700 .config/nfltr relay
COPY console.py site-1.yaml ./
CMD ["sleep", "infinity"]
