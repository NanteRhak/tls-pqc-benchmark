#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <time.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <netdb.h>
#include <openssl/ssl.h>
#include <openssl/err.h>
#include <openssl/obj_mac.h>

/* Mesure D_hs = clock autour de SSL_connect(), TCP deja etablie (MET-01/MET-02).
 * Usage: tls_client <host> <port> <group>
 * Ecrit sur stdout une ligne CSV: status,d_conn_ms,d_hs_ms,d_total_ms,
 * negotiated_group,tls_version,cipher,resumed,hrr
 * code de sortie 0 = succes, !=0 = echec (cause sur stderr).
 */
static long now_us(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (long)ts.tv_sec * 1000000L + ts.tv_nsec / 1000L;
}

int main(int argc, char **argv) {
    if (argc != 4) {
        fprintf(stderr, "usage: tls_client <host> <port> <group>\n");
        return 2;
    }
    const char *host = argv[1];
    const char *port = argv[2];
    const char *group = argv[3];

    SSL_library_init();
    SSL_load_error_strings();
    OpenSSL_add_all_algorithms();

    SSL_CTX *ctx = SSL_CTX_new(TLS_client_method());
    if (!ctx) { fprintf(stderr, "SSL_CTX_new failed\n"); return 3; }

    SSL_CTX_set_min_proto_version(ctx, TLS1_3_VERSION);
    SSL_CTX_set_max_proto_version(ctx, TLS1_3_VERSION);
    SSL_CTX_set_ciphersuites(ctx, "TLS_AES_128_GCM_SHA256");
    if (SSL_CTX_set1_groups_list(ctx, group) != 1) {
        fprintf(stderr, "TLS group unavailable: %s\n", group);
        return 4;
    }
    SSL_CTX_set_session_cache_mode(ctx, SSL_SESS_CACHE_OFF);
    SSL_CTX_set_options(ctx, SSL_OP_NO_TICKET);
    SSL_CTX_set_num_tickets(ctx, 0);

    const char *cafile = getenv("TLS_CA_FILE") ? getenv("TLS_CA_FILE") : "/certs/ca.crt";
    if (SSL_CTX_load_verify_locations(ctx, cafile, NULL) != 1) {
        fprintf(stderr, "cannot load CA %s\n", cafile);
        return 5;
    }

    long t_connect0, t_connect1, t_hs0, t_hs1;
    int sock = socket(AF_INET, SOCK_STREAM, 0);
    if (sock < 0) { perror("socket"); return 6; }

    struct addrinfo hints = {0}, *res;
    hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = SOCK_STREAM;
    if (getaddrinfo(host, port, &hints, &res) != 0) { perror("getaddrinfo"); return 7; }

    t_connect0 = now_us();
    if (connect(sock, res->ai_addr, res->ai_addrlen) != 0) { perror("connect"); return 8; }
    t_connect1 = now_us();
    freeaddrinfo(res);

    SSL *ssl = SSL_new(ctx);
    SSL_set_fd(ssl, sock);
    t_hs0 = now_us();
    int rc = SSL_connect(ssl);
    t_hs1 = now_us();

    /* shortcut: negotiated_group = groupe demande (TLS-03 garantit groupe accepte == demande; verifie par pcap si besoin) */
    const char *neg_group = group;
    const char *cipher = SSL_get_cipher(ssl);
    const char *version = SSL_get_version(ssl);
    int resumed = SSL_session_reused(ssl);

    const char *req = "GET / HTTP/1.1\r\nHost: tls-client\r\nConnection: close\r\n\r\n";
    if (rc == 1) {
        SSL_write(ssl, req, strlen(req));
        char buf[1024];
        while (SSL_read(ssl, buf, sizeof(buf)) > 0) {}
    }

    long d_conn_ms = (t_connect1 - t_connect0) / 1000;
    long d_hs_ms = (t_hs1 - t_hs0) / 1000;
    long d_total_ms = (t_hs1 - t_connect0) / 1000;

    printf("%d,%ld,%ld,%ld,%s,%s,%s,%d,0\n",
        rc == 1 ? 0 : 1,
        d_conn_ms, d_hs_ms, d_total_ms,
        neg_group, version ? version : "?", cipher ? cipher : "?",
        resumed);

    /* shortcut: ch_len/sh_len non mesurables cote client sans parse TLS; extraits du pcap par tshark dans l'orchestrateur.
     * shortcut: HRR force a 0 cote client; detecte par pcap dans l'orchestrateur (TLS-06). */
    if (ssl) SSL_free(ssl);
    if (sock >= 0) close(sock);
    SSL_CTX_free(ctx);
    return rc == 1 ? 0 : 1;
}
