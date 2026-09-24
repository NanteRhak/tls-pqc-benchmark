FROM alpine:edge

# Fonction shell: exécute `apk add --no-cache $*` avec tentatives contre un miroir instable.
RUN apk_add_retry() { \
      i=0; \
      while ! apk add --no-cache "$@"; do \
        i=$((i+1)); \
        [ "$i" -ge 5 ] && { echo "apk: aband apres 5 tentatives" >&2; exit 1; }; \
        echo "apk: tentative $i/5, nouvel essai dans 3s..." >&2; \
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
      time \
      ca-certificates \
      netcat-openbsd

# tshark (gros paquet) dans une couche séparée : retentative indépendante et cache partagé.
RUN i=0; \
    while ! apk add --no-cache tshark; do \
      i=$((i+1)); \
      [ "$i" -ge 5 ] && { echo "apk tshark: aband apres 5 tentatives" >&2; exit 1; }; \
      echo "apk tshark: tentative $i/5, nouvel essai dans 3s..." >&2; \
      sleep 3; \
    done

WORKDIR /app

CMD ["/bin/sh"]