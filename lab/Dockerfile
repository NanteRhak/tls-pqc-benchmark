FROM alpine:edge

# Shell helper: run `apk add --no-cache $*` with retries against an unstable mirror.
RUN apk_add_retry() { \
      i=0; \
      while ! apk add --no-cache "$@"; do \
        i=$((i+1)); \
        [ "$i" -ge 5 ] && { echo "apk: giving up after 5 attempts" >&2; exit 1; }; \
        echo "apk: attempt $i/5 failed, retrying in 3s..." >&2; \
        sleep 3; \
      done; \
    }; \
    apk_add_retry \
      bash \
      coreutils \
      iproute2 \
      openssl \
      python3 \
      tcpdump \
      procps \
      ca-certificates \
      netcat-openbsd

# tshark is a large package in its own layer: independent retries and shared cache.
RUN i=0; \
    while ! apk add --no-cache tshark; do \
      i=$((i+1)); \
      [ "$i" -ge 5 ] && { echo "apk tshark: giving up after 5 attempts" >&2; exit 1; }; \
      echo "apk tshark: attempt $i/5 failed, retrying in 3s..." >&2; \
      sleep 3; \
    done

WORKDIR /app

CMD ["/bin/sh"]
