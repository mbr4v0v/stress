# Resultados

Los tiempos se cuentan en segundos desde el inicio de cada prueba.

## Prueba 1: llenado

| Escalón | Tiempo hasta estar listo |
|---|---|
| 0 → 100 | 28 s |
| 100 → 200 | 28 s |
| 200 → 300 | 31 s |
| 300 → 330 | 8 s, con 303 en marcha y 27 en `Pending` |

- Con todo lleno, la memoria de los workers quedó entre el 57 % y el 67 %.
- La API respondió en menos de 170 ms durante los 2 minutos en que se mantuvo lleno. Mientras se creaban los pods llegó a 528 ms.
- Cada pod vacío gastó entre 6 y 8 MiB, según el aumento de memoria de los nodos.

## Prueba 2: CPU al máximo

| Nodo | CPU usada | *Steal* |
|---|---|---|
| control1 | 0.95 | 1.29 |
| worker1 | 2.29 | 1.68 |
| worker2 | 2.26 | 1.70 |
| worker3 | 2.23 | 1.76 |

Núcleos, media de 2 minutos. La CPU libre de los tres workers fue 0. La respuesta más lenta de la API fue de 575 ms.

## Prueba 3: memoria al límite en worker3

| Segundo | Qué pasó |
|---|---|
| 0 | Empieza la carga |
| 108 | Quedan 476 MiB disponibles |
| 117 | Primera petición web fallida. El nodo deja de responder |
| 163 | El nodo pasa a `NotReady`. Última petición fallida |
| 272 | El kubelet vuelve a responder |
| 283 | El nodo vuelve a `Ready` |

- **Web, en el conjunto de las pruebas:** 2034 peticiones correctas y 21 fallidas, todas en esta prueba.
- **Daños:** un reinicio de metrics-server.
- **No hubo** OOM ni expulsiones por memoria, y no se activó ninguna alerta.
- El Job terminó como `Failed`, con 11 de 14 pods completados. La causa más probable es su tope de 7 minutos.

## Primera ronda

| Prueba | Resultado |
|---|---|
| 250 pods en tandas de 50 | 250 de 250 en 6 min 8 s. CPU máxima de los workers: 26 % |
| 6 pods con CPU y memoria | 6 de 6 en 5 min 5 s. CPU estable en torno al 57 %, con 1.1 a 1.25 núcleos de *steal* por worker |

## Archivos

| Archivo | Contenido |
|---|---|
| `prueba1-llenado.csv` | Pods por nodo, latencia de la API y peticiones web |
| `prueba2-cpu.csv` | Lo mismo, durante la carga de CPU |
| `prueba3-memoria.csv` | Lo mismo, durante la carga de memoria |
| `prueba3-memoria-worker3.csv` | Memoria disponible en worker3. Vacío significa que el nodo no respondió |
| `ronda1-scheduling.csv` y `ronda1-carga.csv` | Pods, CPU y memoria por nodo en la primera ronda |

Hay tres cosas que tener en cuenta al leerlos:

- `web_ok_10s` y `web_fallo_10s` cuentan los últimos 10 segundos. Las muestras se solapan, así que no se deben sumar.
- Cuando un nodo no responde, sus pods siguen contando como en marcha: Kubernetes muestra el último estado que conoce.
- El reparto por worker incluye las 6 réplicas web.
