# Manual de las pruebas de estrés

1. [Qué se prueba y por qué](#1-qué-se-prueba-y-por-qué)
2. [Preparar los archivos](#2-preparar-los-archivos)
3. [Ver qué pasa en vivo](#3-ver-qué-pasa-en-vivo)
4. [Prueba 1: llenar los workers](#4-prueba-1-llenar-los-workers)
5. [Prueba 2: CPU al máximo](#5-prueba-2-cpu-al-máximo)
6. [Prueba 3: memoria al límite](#6-prueba-3-memoria-al-límite)
7. [Limpiar](#7-limpiar)
8. [Proteger los nodos](#8-proteger-los-nodos)
9. [Próxima ronda](#9-próxima-ronda)
10. [Palabras que aparecen aquí](#10-palabras-que-aparecen-aquí)

## 1. Qué se prueba y por qué

Un clúster puede quedarse sin tres cosas, y cada una falla de forma distinta:

| Se agota | Qué pasa |
|---|---|
| **Plazas para pods** | Los pods nuevos esperan en `Pending`. Lo que ya funciona sigue igual |
| **CPU** | Todo va más lento, pero nada se cae |
| **Memoria** | Es lo más peligroso: puede caer el nodo entero |

![Qué corre en cada nodo](imagenes/arquitectura.svg)

Mientras duran las pruebas, una **sonda** pide una página web unas 2 veces por segundo. Así se sabe si alguien que usara el clúster notaría el problema.

El clúster de ejemplo tiene un control-plane y tres workers. Son máquinas virtuales con 4 vCPU, y los workers tienen unos 3.7 GiB de memoria. Usa Kubernetes 1.33.

## 2. Preparar los archivos

**Hace falta:** `kubectl` con permisos de administrador, `python3`, metrics-server para ver la CPU y la memoria, y salida a internet para descargar `busybox`. Para ver el *steal* en la pantalla también hace falta Prometheus en el namespace `monitoring`.

**Antes de empezar, haz una copia (snapshot) de las máquinas virtuales.**

Mira cómo se llaman tus nodos:

```bash
kubectl get nodes
```

Cambia los nombres de ejemplo por los tuyos, desde la carpeta `pruebas/`:

```bash
sed -i 's/hostname: control1/hostname: TU_CONTROL_PLANE/' 00-base.yaml
sed -i 's/hostname: worker3/hostname: TU_WORKER/' 30-memoria.yaml
export CONTROL=TU_CONTROL_PLANE    # lo usa pruebas.sh
```

Crea la base y mide cinco segundos para confirmar que todo responde:

```bash
./pruebas.sh preparar
./pruebas.sh medir 5
```

### Protecciones incluidas

- **Prioridad baja:** si un servicio propio necesita sitio, desplaza a los pods de prueba.
- **Tiempo máximo:** los Jobs de CPU y memoria se detienen solos a los 7 minutos.
- **Freno automático:** mientras `medir` está en marcha, retira la carga si la API falla o tarda más de 3 segundos tres veces seguidas, o si al control-plane le quedan menos de 500 MiB.

> **El freno no vigila la memoria de los workers.** En la prueba 3 no actuó cuando worker3 se congeló. Es una mejora pendiente.

## 3. Ver qué pasa en vivo

En otra terminal, de unas 120 columnas:

```bash
./pantalla.py
```

Muestra los pods por nodo, el estado, la CPU, la memoria y el *steal* de cada uno, las peticiones web correctas y fallidas, y los últimos avisos. Solo lee. Se cierra con Ctrl+C.

En Grafana sirven los paneles *Kubernetes / Kubelet* y *Node Exporter / USE Method / Cluster*.

## 4. Prueba 1: llenar los workers

Cada nodo admite 110 pods por defecto. Aquí se sube por escalones hasta pedir más de los que caben:

```bash
for n in 100 200 300 330; do
  ./pruebas.sh llenar $n
  ./pruebas.sh medir 40 llenado-$n
done
```

![Pods en marcha durante el llenado](imagenes/llenado.svg)

**Qué mirar:** los que no caben se quedan en `Pending`, y la web no debe fallar.

Antes de seguir, retira el relleno y espera a que el clúster se calme:

```bash
./pruebas.sh llenar 0
```

## 5. Prueba 2: CPU al máximo

Pone un pod con 4 procesos de cálculo en cada worker durante 5 minutos:

```bash
./pruebas.sh cpu
./pruebas.sh medir 300 cpu
```

![CPU usada y perdida en cada nodo](imagenes/cpu.svg)

**Qué mirar:** el *steal*. Es CPU que la máquina virtual pide y el servidor físico no le da. `kubectl top nodes` no lo cuenta: marcaba un 57 % cuando a los workers no les quedaba CPU libre.

Si el *steal* es alto, dar más vCPU a las máquinas no ayuda, porque el límite está en el servidor físico.

## 6. Prueba 3: memoria al límite

> **Esta prueba puede congelar el nodo.** Se hace en un solo worker. Elige uno cuyos servicios puedas perder unos minutos.

Cada 10 segundos, un pod nuevo ocupa 200 MiB. Cada uno termina solo a los 4 minutos:

```bash
./pruebas.sh memoria
./pruebas.sh medir 440 memoria
```

Lo esperado era que Kubernetes expulsara algún pod al quedar poca memoria. **No ocurrió:**

![Qué pasó y por qué](imagenes/congelamiento.svg)

El nodo dejó de responder con 476 MiB disponibles. Durante 46 segundos fallaron algunas peticiones web, hasta que Kubernetes lo marcó como `NotReady` y dejó de enviarle tráfico.

## 7. Limpiar

Borra el namespace de pruebas y las dos prioridades:

```bash
./pruebas.sh limpiar
```

## 8. Proteger los nodos

**Esta configuración es una propuesta y todavía no se ha probado en este clúster.** En cada worker, en `/var/lib/kubelet/config.yaml`:

```yaml
systemReserved:
  memory: 300Mi
kubeReserved:
  memory: 300Mi
evictionHard:
  memory.available: 500Mi
  nodefs.available: 10%
  nodefs.inodesFree: 5%
  imagefs.available: 15%
  imagefs.inodesFree: 5%
```

Guarda antes una copia del archivo, aplica el cambio en un nodo cada vez y reinicia el kubelet con `sudo systemctl restart kubelet`. Hay que escribir los cinco valores de `evictionHard`: si se pone solo uno, los demás pierden su valor por defecto.

La contrapartida es que cada nodo ofrece menos memoria a los pods, en este caso unos 1000 MiB menos que con la configuración por defecto.

También ayuda poner `limits` de memoria a las aplicaciones y una alerta que avise antes de llegar a ese punto. En la prueba 3 no se activó ninguna alerta.

## 9. Próxima ronda

![Plan de la próxima ronda](imagenes/plan.svg)

| Fase | Prueba | Qué se quiere saber |
|---|---|---|
| **A** | Ampliar la memoria de los workers y aplicar la protección | Preparación |
| **B** | Repetir la prueba de memoria | Si ahora se expulsan pods y el nodo aguanta |
| **C** | Llenar hasta unos 690 pods | El nuevo techo |
| **D** | Borrar todo y recrearlo de golpe | Cómo responden la API y etcd |
| **E** | Actualizar 300 réplicas web con tráfico | Si se corta el servicio |
| **F** | Simular la caída de uno, dos y tres workers | Cuánto tarda en recuperarse |

Con una red `/24` por nodo hay unas 250 direcciones para pods, así que ese sería el siguiente límite.

**Para simular la caída sin apagar la máquina**, se desconecta su tarjeta de red desde el hipervisor. Para el clúster, el nodo está muerto, pero los discos no corren el riesgo de un apagado brusco.

## 10. Palabras que aparecen aquí

| Palabra | Qué significa |
|---|---|
| **Pod** | La unidad más pequeña que ejecuta Kubernetes: uno o más contenedores |
| **Worker** | Máquina donde corren las aplicaciones |
| **Control-plane** | Máquina que coordina el clúster |
| **Kubelet** | Programa que maneja los pods dentro de cada nodo |
| **`Pending`** | El pod existe, pero todavía no tiene sitio |
| **`NotReady`** | El nodo no responde al control-plane |
| **Expulsión (*eviction*)** | Kubernetes retira pods de un nodo para protegerlo |
| **OOM** | El sistema mata un proceso porque no queda memoria |
| ***Steal*** | CPU que una máquina virtual pide y el servidor físico no le da |
