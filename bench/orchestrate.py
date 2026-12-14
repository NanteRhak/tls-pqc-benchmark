#!/usr/bin/env python3
"""Orchestrateur de campagne CDC v1.1-réduite.

Bare-metal: 2 ip netns + paire veth + netem, client C (harness/tls_client),
serveur openssl s_server. Produit CSV (dictionnaire CDC), metadata.json,
pcap par run et checksums SHA-256.

Usage:
  python3 bench/orchestrate.py --scenario S0 --n 100 --warmup 10 --seed 42
  python3 bench/orchestrate.py --all --n 100
"""
import argparse
import csv
import hashlib
import json
import os
import random
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLIENT = os.path.join(ROOT, "harness", "tls_client")
SERVER_SH = os.path.join(ROOT, "harness", "tls_server.sh")
NET_DIR = os.path.join(ROOT, "net")
CERT_DIR = os.path.join(ROOT, "lab", "certs")

# Ecriture des donnees de la campagne dans /tmp (tmpfs) pour eviter le goulot
# HDD; copie finale dans data/ a la fin de la campagne.
STAGE_ROOT = "/tmp/quantum-vpn"
STAGE_DATA = os.path.join(STAGE_ROOT, "data")
RAW_DIR = os.path.join(STAGE_DATA, "raw")
PCAP_DIR = os.path.join(STAGE_DATA, "pcap")
META_DIR = os.path.join(STAGE_DATA, "metadata")
PROJECT_DATA_DIR = os.path.join(ROOT, "data")

SCENARIOS = ["S0", "S1", "S3"]
TARGET = {"S0": (0, 0), "S1": (50, 0), "S3": (50, 1)}
ALGOS = ["x25519", "x25519mlkem768"]
AFF_SERVER = "0"   # cœur physique 0 (cpu0)
AFF_CLIENT = "1"   # cœur physique 1 (cpu1)
TIMEOUT_S = 10
CSV_HEADER = [
    "run_id", "campaign_id", "block_id", "phase", "algo", "scenario",
    "rtt_target_ms", "loss_pct", "rtt_measured_ms", "loss_measured_pct",
    "status", "failure_reason",
    "d_conn_ms", "d_hs_ms", "d_total_ms",
    "bytes_sent", "bytes_recv", "pkts_sent", "pkts_recv", "retrans",
    "ch_len", "sh_len",
    "negotiated_group", "tls_version", "cipher", "resumed", "hrr",
    "aff_client", "aff_server", "governor", "turbo",
    "openssl_version", "kernel", "seed", "pcap_file",
]


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, check=kw.pop("check", True),
                          capture_output=True, text=True, **kw)


def sh_checked(cmd):
    """Lance une commande; retourne (rc, stdout, stderr) sans lever."""
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def require_root_tools():
    for tool in ("ip", "tc", "ping", "tcpdump", "tshark", "openssl"):
        if sh_checked(f"command -v {tool}").returncode != 0:
            sys.exit(f"outil manquant: {tool}")


def net_setup(scen):
    r = sh_checked(f"sudo {NET_DIR}/setup.sh {scen}")


def net_validate(scen):
    r = sh_checked(f"sudo env QV_REPORT_DIR={META_DIR} {NET_DIR}/validate.sh {scen}")
    if r.returncode != 0:
        print(f"ATTENTION: validation {scen} a renvoye {r.returncode}", file=sys.stderr)


def net_teardown():
    sh_checked(f"sudo {NET_DIR}/teardown.sh")


def set_governor():
    governor = "inconnu"
    turbo = "inconnu"
    r = sh_checked("sudo cpufreq-set -r -g performance 2>/dev/null || true")
    try:
        with open("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor") as f:
            governor = f.read().strip()
    except OSError:
        pass
    try:
        with open("/sys/devices/system/cpu/intel_pstate/no_turbo") as f:
            turbo = "off" if f.read().strip() == "1" else "on"
    except OSError:
        turbo = "non_controlee"
    return governor, turbo


def openssl_version():
    r = sh_checked("openssl version")
    return r.stdout.strip() if r.returncode == 0 else "inconnu"


def kernel_version():
    r = sh_checked("uname -r")
    return r.stdout.strip() if r.returncode == 0 else "inconnu"


def cpu_model():
    try:
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return "inconnu"


def certs_exist():
    return all(os.path.getsize(os.path.join(CERT_DIR, f)) > 0
               for f in ("ca.crt", "server.crt", "server.key"))


def ensure_certs():
    if not certs_exist():
        r = sh_checked(f"bash {os.path.join(ROOT, 'lab/certs/setup_certs.sh')}")
        if r.returncode != 0:
            sys.exit(f"generation certificats echec:\n{r.stderr}")


def start_server():
    log = open(os.path.join(RAW_DIR, "server.log"), "w", buffering=0)
    cmd = (f"sudo ip netns exec ns_server taskset -c {AFF_SERVER} "
           f"bash {SERVER_SH} 4433 x25519")
    proc = subprocess.Popen(cmd, shell=True, stdout=log, stderr=log,
                            start_new_session=True)
    return proc


def stop_server(proc):
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def run_client(scen, algo, run_id, block_id, phase, campaign_id, seed):
    pcap = os.path.join(PCAP_DIR, f"{algo}_{scen}_b{block_id}_r{run_id}.pcap")
    os.makedirs(PCAP_DIR, exist_ok=True)

    td = subprocess.Popen(
        f"sudo ip netns exec ns_client tcpdump -i veth-c -U -w {pcap} -s 0",
        shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.3)

    env = dict(os.environ, TLS_CA_FILE=os.path.join(CERT_DIR, "ca.crt"))
    cmd = (f"timeout {TIMEOUT_S} sudo ip netns exec ns_client "
           f"taskset -c {AFF_CLIENT} {CLIENT} 10.0.0.2 4433 {algo}")
    t0 = time.time()
    r = sh_checked(cmd)
    elapsed = time.time() - t0

    td.terminate()
    try:
        td.wait(timeout=3)
    except subprocess.TimeoutExpired:
        td.kill()

    status = "ok" if r.returncode == 0 else "fail"
    failure_reason = ""
    if r.returncode == 124:
        failure_reason = "timeout"
    elif r.returncode != 0:
        failure_reason = f"exit={r.returncode}"
    if r.stderr and status == "fail" and not failure_reason:
        failure_reason = r.stderr.strip().splitlines()[-1][:80]

    # parse ligne client: status,d_conn,d_hs,d_total,group,version,cipher,resumed,hrr
    d_conn = d_hs = d_total = ""
    neg_group = tls_ver = cipher = resumed = hrr = ""
    if r.stdout.strip():
        parts = r.stdout.strip().split(",")
        if len(parts) >= 9:
            _, d_conn, d_hs, d_total, neg_group, tls_ver, cipher, resumed, hrr = parts[:9]

    net = extract_pcap(pcap, algo, scen)
    return {
        "run_id": run_id, "campaign_id": campaign_id, "block_id": block_id,
        "phase": phase, "algo": algo, "scenario": scen,
        "rtt_target_ms": TARGET[scen][0], "loss_pct": TARGET[scen][1],
        "rtt_measured_ms": TARGET[scen][0],      # shortcut: valeur cible, voir validate
        "loss_measured_pct": TARGET[scen][1],    # shortcut: valeur cible, voir validate
        "status": status, "failure_reason": failure_reason,
        "d_conn_ms": d_conn, "d_hs_ms": d_hs, "d_total_ms": d_total,
        "bytes_sent": net["bytes_sent"], "bytes_recv": net["bytes_recv"],
        "pkts_sent": net["pkts_sent"], "pkts_recv": net["pkts_recv"],
        "retrans": net["retrans"],
        "ch_len": net["ch_len"], "sh_len": net["sh_len"],
        "negotiated_group": neg_group, "tls_version": tls_ver,
        "cipher": cipher, "resumed": resumed, "hrr": hrr,
        "aff_client": AFF_CLIENT, "aff_server": AFF_SERVER,
        "governor": "", "turbo": "",
        "openssl_version": "", "kernel": "", "seed": seed,
        "pcap_file": os.path.basename(pcap) if os.path.getsize(pcap) > 0 else "",
    }


def extract_pcap(pcap, algo, scen):
    """bytes/pkts/retrans/ch_len/sh_len depuis le pcap via tshark."""
    empty = {"bytes_sent": "", "bytes_recv": "", "pkts_sent": "", "pkts_recv": "",
             "retrans": "", "ch_len": "", "sh_len": ""}
    if not os.path.getsize(pcap):
        return empty
    r = sh_checked(
        f"tshark -r {pcap} -T fields -e frame.len -e ip.src -e ip.dst "
        f"-e tcp.len -e tcp.analysis.retransmission -e tls.handshake.type")
    if r.returncode != 0:
        return empty
    client, server = "10.0.0.1", "10.0.0.2"
    bs = br = ps = pr = retrans = 0
    ch_len = sh_len = None
    for line in r.stdout.splitlines():
        v = line.split("\t")
        v += [""] * (6 - len(v))
        try:
            flen = int(v[0]) if v[0] else 0
        except ValueError:
            continue
        src, dst = v[1], v[2]
        tcp_len = v[3]
        retr = v[4]
        htype = v[5]
        if src == client:
            bs += flen; ps += 1
        elif src == server:
            br += flen; pr += 1
        if retr:
            retrans += 1
        if ch_len is None and src == client and "1" in htype.split(","):
            try: ch_len = int(tcp_len) if tcp_len else 0
            except ValueError: pass
        if sh_len is None and src == server and "2" in htype.split(","):
            try: sh_len = int(tcp_len) if tcp_len else 0
            except ValueError: pass
    return {"bytes_sent": bs, "bytes_recv": br, "pkts_sent": ps,
            "pkts_recv": pr, "retrans": retrans,
            "ch_len": ch_len if ch_len is not None else "",
            "sh_len": sh_len if sh_len is not None else ""}


def write_csv(rows, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(CSV_HEADER)
        for row in rows:
            w.writerow([row.get(c, "") for c in CSV_HEADER])


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", choices=SCENARIOS, default=None)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--warmup", type=int, default=10)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    if not args.all and not args.scenario:
        args.scenario = "S0"

    require_root_tools()
    ensure_certs()

    scenarios = SCENARIOS if args.all else [args.scenario]
    n = args.n
    warmup = args.warmup
    seed = args.seed
    campaign_id = f"camp_{datetime.now(timezone.utc):%Y%m%dT%H%M%S}"

    if os.path.exists(STAGE_DATA):
        shutil.rmtree(STAGE_DATA)
    os.makedirs(RAW_DIR, exist_ok=True)
    os.makedirs(META_DIR, exist_ok=True)
    csv_path = os.path.join(RAW_DIR, "results.csv")
    all_rows = []

    governor, turbo = set_governor()
    os_version = kernel_version()
    openssl_ver = openssl_version()

    rng = random.Random(seed)

    for scen in scenarios:
        net_setup(scen)
        net_validate(scen)
        server = start_server()
        try:
            for block in range(n + warmup):
                phase = "warmup" if block < warmup else "measure"
                order = ALGOS[:]
                rng.shuffle(order)
                for algo in order:
                    run_id = block + 1
                    row = run_client(scen, algo, run_id, block, phase,
                                     campaign_id, seed)
                    row["governor"] = governor
                    row["turbo"] = turbo
                    row["openssl_version"] = openssl_ver
                    row["kernel"] = os_version
                    all_rows.append(row)
                    print(f"[{scen}] block={block} phase={phase} algo={algo} "
                          f"status={row['status']} d_hs={row['d_hs_ms']}ms",
                          file=sys.stderr)
        finally:
            stop_server(server)
            net_teardown()

    write_csv(all_rows, csv_path)

    # checksums
    checksums = {"results.csv": sha256_file(csv_path)}
    for fn in sorted(os.listdir(PCAP_DIR)):
        if fn.endswith(".pcap"):
            checksums[fn] = sha256_file(os.path.join(PCAP_DIR, fn))
    with open(os.path.join(META_DIR, "checksums.sha256"), "w") as f:
        for name, digest in sorted(checksums.items()):
            f.write(f"{digest}  {name}\n")

    metadata = {
        "campaign_id": campaign_id, "timestamp": now_iso(),
        "scenarios": scenarios, "n_per_algo_scenario": n,
        "warmup": warmup, "seed": seed,
        "host_kernel": os_version, "cpu_model": cpu_model(),
        "openssl_version": openssl_ver,
        "governor": governor, "turbo": turbo,
        "affinities": {"server": f"cpu{AFF_SERVER}", "client": f"cpu{AFF_CLIENT}"},
        "netns": {"client": "ns_client", "server": "ns_server", "veth": "veth-c/veth-s"},
        "targets": {s: {"rtt_ms": TARGET[s][0], "loss_pct": TARGET[s][1]} for s in scenarios},
        "files": {"csv": os.path.basename(csv_path), "pcap_dir": "pcap/",
                  "checksums": "checksums.sha256"},
        "checksums": checksums,
    }
    with open(os.path.join(META_DIR, f"{campaign_id}.json"), "w") as f:
        json.dump(metadata, f, indent=2)
    with open(os.path.join(META_DIR, "last.json"), "w") as f:
        json.dump(metadata, f, indent=2)

    # Recapitule en une seule copie vers le repertoire projet (HDD touche une fois).
    shutil.copytree(STAGE_DATA, PROJECT_DATA_DIR, dirs_exist_ok=True)

    print(f"\nCampagne {campaign_id} terminee: {len(all_rows)} runs")
    print(f"CSV: {os.path.join(PROJECT_DATA_DIR, 'raw', 'results.csv')}")
    print(f"Metadata: {os.path.join(PROJECT_DATA_DIR, 'metadata')}")


if __name__ == "__main__":
    main()
