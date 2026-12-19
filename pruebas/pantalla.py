#!/usr/bin/env python3
"""Pantalla en vivo de las pruebas de estrés. Solo lee. Salir: Ctrl+C.
Uso: ./pantalla.py            (se refresca cada 3 s)
     ./pantalla.py --una-vez  (una sola imagen)"""
import json, subprocess, sys, time, urllib.parse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

NS = "pruebas-estres"
FASE = Path(__file__).resolve().parent / "resultados" / "fase.txt"
PROM = "/api/v1/namespaces/monitoring/services/prometheus-operated:9090/proxy/api/v1/query?query="
R, V, A, Z, G, N, F = "\033[31m", "\033[32m", "\033[33m", "\033[36m", "\033[90m", "\033[1m", "\033[0m"

def k(*args):
    try:
        r = subprocess.run(["kubectl", "--request-timeout=5s", *args], capture_output=True, text=True, timeout=8)
        return r.stdout if r.returncode == 0 else None
    except subprocess.TimeoutExpired:
        return None

def prom(q):
    s = k("get", "--raw", PROM + urllib.parse.quote(q))
    try:
        return {x["metric"]["instance"].split(":")[0]: float(x["value"][1]) for x in json.loads(s)["data"]["result"]}
    except Exception:
        return {}

def barra(valor, total, ancho=40):
    n = min(ancho, round(ancho * valor / total)) if total else 0
    color = R if valor >= total * .9 else A if valor >= total * .65 else V
    return f"{color}{'█' * n}{G}{'░' * (ancho - n)}{F}"

def api():
    t = time.time(); s = k("get", "--raw", "/readyz")
    return s is not None, int((time.time() - t) * 1000)

def imagen():
    with ThreadPoolExecutor(8) as ex:
        f = dict(
            nodos=ex.submit(k, "get", "nodes", "-o", "json"),
            pods=ex.submit(k, "get", "pods", "-A", "--no-headers", "-o",
                "custom-columns=NS:.metadata.namespace,P:.metadata.name,N:.spec.nodeName,F:.status.phase,D:.metadata.deletionTimestamp,A:.metadata.labels.app,L:.status.conditions[?(@.type=='Ready')].status"),
            top=ex.submit(k, "top", "nodes", "--no-headers"),
            steal=ex.submit(prom, 'avg by (instance)(rate(node_cpu_seconds_total{mode="steal"}[2m]))*100'),
            sonda=ex.submit(k, "logs", "-n", NS, "sonda", "--since=10s"),
            ev=ex.submit(k, "get", "events", "-n", NS, "--field-selector=type=Warning", "--sort-by=.lastTimestamp", "--no-headers",
                "-o", "custom-columns=R:.reason,O:.involvedObject.name,M:.message"),
            api=ex.submit(api))
        d = {c: x.result() for c, x in f.items()}
    s = [f"{N}{Z}═══ PRUEBAS DE ESTRÉS ═══{F}  {time.strftime('%H:%M:%S')}",
         f"Fase: {N}{FASE.read_text().strip() if FASE.exists() else 'sin empezar'}{F}", ""]
    ok, ms = d["api"]
    s.append(f"API: {V if ok and ms < 1000 else R}{'responde' if ok else 'NO RESPONDE'} ({ms} ms){F}")
    if not d["nodos"] or d["pods"] is None:
        return "\n".join(s + [f"{R}Sin datos del clúster; reintentando...{F}"])
    total, apps, caidos, estados = Counter(), defaultdict(Counter), [], Counter()
    for l in d["pods"].splitlines():
        ns, p, nodo, fase, borr, app, listo = l.split()
        if fase in ("Succeeded", "Failed"):
            if ns == NS: estados[fase] += 1
            continue
        if nodo != "<none>": total[nodo] += 1
        if ns == NS:
            estados["Terminating" if borr != "<none>" else fase] += 1
            if nodo != "<none>": apps[nodo][app] += 1
        elif listo != "True": caidos.append(f"{ns}/{p}")
    top = {l.split()[0]: l.split() for l in (d["top"] or "").splitlines()}
    s += ["", f"{N}PODS POR NODO{F}"]
    nodos = json.loads(d["nodos"])["items"]
    for n in nodos:
        nom = n["metadata"]["name"]; mx = int(n["status"]["allocatable"]["pods"])
        s.append(f"  {nom:8} {barra(total[nom], mx)} {total[nom]:3}/{mx}  {G}" + " ".join(f"{a}:{c}" for a, c in sorted(apps[nom].items())) + F)
    s += ["", f"{N}NODOS      ESTADO      CPU                        MEMORIA                    STEAL{F}"]
    for n in nodos:
        nom = n["metadata"]["name"]
        listo = any(c["type"] == "Ready" and c["status"] == "True" for c in n["status"]["conditions"])
        ip = next(a["address"] for a in n["status"]["addresses"] if a["type"] == "InternalIP")
        est = f"{V}Ready   {F}" if listo else f"{R}{N}CAÍDO   {F}"
        t = top.get(nom)
        try: c, m = int(t[2].strip("%")), int(t[4].strip("%")); uso = f"{barra(c,100,20)} {c:3}%  {barra(m,100,20)} {m:3}%"
        except Exception: uso = f"{G}{'sin datos':52}{F}"
        st = d["steal"].get(ip)
        s.append(f"  {nom:8} {est}   {uso}  " + (f"{R if st > 20 else A if st > 5 else V}{st:4.0f}%{F}" if st is not None else f"{G}  --{F}"))
    s += ["", f"{N}PODS DE PRUEBA{F}  " + ("   ".join(f"{V if e in ('Running','Succeeded') else A if e != 'Failed' else R}{e}: {c}{F}" for e, c in sorted(estados.items())) or "ninguno")]
    if d["sonda"]:
        o = sum(l.startswith("OK") for l in d["sonda"].splitlines()); x = sum(l == "FALLO" for l in d["sonda"].splitlines())
        s.append(f"{N}WEB (últimos 10 s){F}  {V}correctas: {o}{F}   {R if x else G}fallidas: {x}{F}")
    else: s.append(f"{N}WEB{F}  {G}aún sin datos{F}")
    s.append(f"{N}TUS SERVICIOS{F}  " + (f"{R}no listos: {', '.join(caidos[:6])}{' y más' if len(caidos) > 6 else ''}{F}" if caidos else f"{V}todos listos{F}"))
    s += ["", f"{N}ÚLTIMOS AVISOS{F}"]
    s += [f"  {A}{' '.join(l.split())[:110]}{F}" for l in (d["ev"] or "").splitlines()[-5:]] or [f"  {G}ninguno{F}"]
    return "\n".join(s)

if "--una-vez" in sys.argv:
    print(imagen()); sys.exit()
try:
    print("\033[?1049h\033[?25l", end="")
    while True:
        t = time.time(); img = imagen()
        print("\033[H" + img.replace("\n", "\033[K\n") + "\033[K\n\033[J" + f"{G}Ctrl+C para salir{F}", end="", flush=True)
        time.sleep(max(0.5, 3 - (time.time() - t)))
except KeyboardInterrupt:
    pass
finally:
    print("\033[?25h\033[?1049l", end="")
