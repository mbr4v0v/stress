#!/bin/bash
# Uso: pruebas.sh preparar | llenar N | cpu | memoria | medir SEGUNDOS [etiqueta] | sonda MINUTOS | limpiar
NS=pruebas-estres; D=$(cd "$(dirname "$0")" && pwd); R=$D/resultados
CONTROL=${CONTROL:-control1}   # nombre del nodo control-plane
MIN_MEM_CONTROL=500   # MiB libres mínimos en el control-plane
MAX_API_MS=3000   # latencia máxima de la API, 3 muestras seguidas
k() { kubectl --request-timeout=8s "$@"; }
frenar() {
  echo "!!! FRENO: $1. Retiro la carga."
  kubectl -n $NS scale deploy/relleno --replicas=0
  kubectl -n $NS delete job --all --wait=false
  exit 2
}
medir() {
  mkdir -p "$R"; local log="$R/$(date +%Y%m%d-%H%M%S)-${2:-medir}.log" fin=$((SECONDS+$1)) malas=0
  while :; do
    local t0=$(date +%s%N) api ok=si
    k get --raw /readyz >/dev/null 2>&1 || ok=no
    api=$(( ($(date +%s%N)-t0)/1000000 ))
    local mem=$(k get --raw /api/v1/nodes/$CONTROL/proxy/stats/summary 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["node"]["memory"]["availableBytes"]//2**20)' 2>/dev/null)
    local nodos=$(k get nodes --no-headers 2>/dev/null | awk '{printf "%s=%s ",$1,$2}')
    local pods=$(k get pods -n $NS -o wide --no-headers 2>/dev/null | awk '{n=$(NF-2); if($3=="Running") r[n]++; else o[$3]++} END{for(i in r) printf "%s:%d ",i,r[i]; for(i in o) printf "| %s:%d ",i,o[i]}')
    local web=$(k logs -n $NS sonda --since=10s 2>/dev/null | awk '/^OK/{a++} /^FALLO/{f++} END{printf "ok=%d fallo=%d",a,f}')
    echo "$(date +%T) api=${api}ms/$ok memcontrol=${mem:-?}Mi | $nodos| $pods| web $web" | tee -a "$log"
    if [ $ok = no ] || [ $api -gt $MAX_API_MS ]; then malas=$((malas+1)); else malas=0; fi
    [ $malas -ge 3 ] && frenar "la API no responde bien"
    [ -n "$mem" ] && [ "$mem" -lt $MIN_MEM_CONTROL ] && frenar "control-plane con $mem MiB libres"
    [ $SECONDS -ge $fin ] && break
    sleep 8
  done
  echo "Registro: $log"
}
case "$1" in
  preparar) kubectl apply -f "$D/00-base.yaml" -f "$D/10-relleno.yaml" &&
            kubectl -n $NS rollout status deploy/web --timeout=120s &&
            kubectl -n $NS wait --for=condition=Ready pod/sonda --timeout=60s ;;
  llenar)   [[ "$2" =~ ^[0-9]+$ ]] || { echo "Falta N"; exit 1; }
            kubectl -n $NS scale deploy/relleno --replicas="$2" ;;
  cpu)      kubectl apply -f "$D/20-cpu.yaml" ;;
  memoria)  kubectl apply -f "$D/30-memoria.yaml" ;;
  medir)    [[ "$2" =~ ^[0-9]+$ ]] || { echo "Faltan segundos"; exit 1; }; medir "$2" "$3" ;;
  sonda)    [[ "$2" =~ ^[0-9]+$ ]] || { echo "Faltan minutos"; exit 1; }
            kubectl logs -n $NS sonda --since="$2m" --timestamps | awk '/FALLO/{f++; if(!p)p=$1; u=$1} /OK/{o++} END{printf "Correctas: %d\nFallidas: %d\nPrimer fallo: %s\nÚltimo fallo: %s\n",o,f,p,u}' ;;
  limpiar)  kubectl delete ns $NS; kubectl delete priorityclass prueba-relleno prueba-web ;;
  *) sed -n 2p "$0"; exit 1 ;;
esac
