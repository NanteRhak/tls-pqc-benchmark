#!/usr/bin/env python3
import csv
import os
import subprocess
import sys

if len(sys.argv) != 10:
    print("usage: extract_metrics.py pcap keylog group delay loss run timestamp client_rc status", file=sys.stderr)
    sys.exit(2)

pcap, keylog, group, delay, loss, run_id, timestamp, client_rc, status = sys.argv[1:]

fields = [
    "frame.time_epoch", "ip.src", "ip.dst", "tcp.stream",
    "tcp.flags.syn", "tcp.flags.ack", "tcp.len",
    "tls.handshake.type", "http.request", "http.response.code"
]
cmd = ["tshark", "-r", pcap, "-T", "fields",
       "-E", f"separator={chr(9)}", "-E", "occurrence=a"]
for field in fields:
    cmd += ["-e", field]
if os.path.exists(keylog ) and os.path.getsize(keylog) > 0:
    cmd += ["-o", f"tls.keylog_file:{keylog}"]

try:
    raw = subprocess.check_output(cmd, text=True, stderr=subprocess.PIPE)
except (subprocess.CalledProcessError, FileNotFoundError):
    raw = ""

rows = []
for line in raw.splitlines():
    values = line.split("\t")
    values += [""] * (len(fields) - len(values))
    try:
        t = float(values[0])
    except ValueError:
        continue
    rows.append(dict(zip(fields, values)))

def truthy(flag):
    return flag in ("1", "True", "true", "TRUE")

client = server = None
for row in rows:
    if truthy(row["tcp.flags.syn"]) and not truthy(row["tcp.flags.ack"]):
        client = row["ip.src"]
        server = row["ip.dst"]
        break
if client is None:
    client, server = "172.28.0.3", "172.28.0.2"
def time_of(predicate):
    for row in rows:
        if predicate(row):
            return float(row["frame.time_epoch"])
    return None

def f(row, key):
    try:
        return float(row[key])
    except (KeyError, TypeError, ValueError):
        return None

syn = time_of(lambda r: r["ip.src"] == client and truthy(r["tcp.flags.syn"]) and not truthy(r["tcp.flags.ack"]))
synack = time_of(lambda r: r["ip.src"] == server and truthy(r["tcp.flags.syn"]) and truthy(r["tcp.flags.ack"]))
client_hello = time_of(lambda r: r["ip.src"] == client and "1" in r["tls.handshake.type"].split(","))
finished = time_of(lambda r: r["ip.src"] == server and "20" in r["tls.handshake.type"].split(","))
# Requête/réponse = premiers segments applicatifs (hors handshake) après la fin du handshake TLS.
request = time_of(lambda r: r["ip.src"] == client and f(r, "tcp.len") > 0 and r["tls.handshake.type"] == "")
response = time_of(lambda r: r["ip.src"] == server and f(r, "tcp.len") > 0 and r["tls.handshake.type"] == "")

def ms(a, b):
    return "" if a is None or b is None else f"{(b-a)*1000:.3f}"

out = [timestamp, run_id, group, delay, loss, status, client_rc,
       ms(syn, synack), ms(client_hello, finished), ms(finished, request),
       ms(request, response), ms(syn, response)]
writer = csv.writer(sys.stdout, lineterminator="\n")
writer.writerow(out)
