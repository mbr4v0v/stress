# Pruebas de estrés en un clúster de Kubernetes

Manual, archivos y resultados de una ronda de pruebas de estrés en un clúster de laboratorio de cuatro nodos: llenarlo de pods, llevar la CPU al máximo y agotar la memoria de un worker. Está pensado para personas que empiezan. Se preparó y ejecutó con ayuda de [Claude Code](https://code.claude.com/docs).

> **Estas pruebas pueden tumbar nodos.** Úsalas solo en un clúster de laboratorio y con una copia de las máquinas virtuales. En la prueba de memoria, un worker quedó fuera del clúster 2 minutos.

## Lo que se encontró

| Prueba | Resultado | Peticiones web fallidas |
|---|---|---|
| **1. Llenado** | 303 pods de relleno en marcha y 27 en `Pending`. El límite son las 110 plazas por nodo | 0 |
| **2. CPU al máximo** | Aguantó 5 minutos. Cada worker perdió unas 1.7 de sus 4 CPU por *steal* | 0 |
| **3. Memoria al límite** | **worker3 se congeló** con 476 MiB libres, sin expulsar ningún pod | 21 en 46 s |

![Memoria disponible en worker3 durante la prueba 3](manual/imagenes/memoria.svg)

**La conclusión más útil:** con la configuración por defecto, un nodo puede congelarse antes de que Kubernetes lo proteja. Conviene reservar memoria para el sistema y subir el umbral de expulsión.

## Contenido

| Carpeta | Qué hay |
|---|---|
| [`manual/`](manual/README.md) | Cómo preparar, ejecutar y leer las pruebas, paso a paso |
| [`resultados/`](resultados/README.md) | Cifras completas y datos en CSV |
| [`pruebas/`](pruebas) | YAML, script de medición y pantalla en vivo |
| [`primera-ronda/`](primera-ronda) | Dos Jobs más sencillos, buenos para empezar |

## Empezar rápido

```bash
cd pruebas
./pruebas.sh preparar      # crea el namespace, la web de prueba y la sonda
./pantalla.py              # en otra terminal: pantalla en vivo
./pruebas.sh llenar 100    # sube el relleno a 100 pods
./pruebas.sh medir 60      # mide durante un minuto
./pruebas.sh limpiar       # borra todo lo creado
```

Antes hay que adaptar los nombres de los nodos: lo explica el [manual](manual/README.md#2-preparar-los-archivos).

Los nombres de las máquinas son de ejemplo y los tiempos se cuentan desde el inicio de cada prueba. El clúster es el del manual [Kubernetes desde cero, operado con Claude](https://github.com/mbr4v0v/kubernetes-desde-cero-operado-con-claude).
