# Kit del reporte de Power BI

El proyecto `.pbip` se arma en Power BI Desktop (Windows). Esta carpeta reúne lo que el reporte necesita, para que el armado sea una lista corta y repetible.

> Estado: el reporte `.pbip` todavía no existe; esta carpeta es solo el kit para armarlo. La especificación Deneb compila con Vega-Lite 5 sobre los datos reales (119 meses, mínimo rotulado). Las medidas DAX **no se probaron** en Power BI Desktop: valídalas al armar el reporte y corrige este archivo si algo cambia.

## 1. Datos

Ejecuta primero el pipeline (`python -m ipc.pipeline`) y carga estos archivos de `data/processed/` con *Obtener datos → Texto/CSV* (UTF-8, separador coma):

| Tabla | Granularidad | Uso |
|---|---|---|
| `incidencias` | período × región × apertura × componente | página 1 (qué rubros empujan la inflación), página 3 (regiones) |
| `precios_relativos` | mes × región × comparación | página 2 (regulados frente a núcleo) |
| `ponderaciones` | región × apertura × componente | tooltip y metodología |
| `ipc_series` | mes × región × serie | detalle opcional hacia el índice original |

No hacen falta relaciones para las tres páginas de abajo: cada visual lee una tabla, y los filtros de `region` usan *Editar interacciones* o una tabla de dimensión `Regiones` (`DISTINCT(incidencias[region])`) relacionada uno a muchos con las tres tablas.

## 2. Medidas (DAX)

```dax
Incidencia (pp) = SUM ( incidencias[incidencia_pp] )

Inflación del período (%) =
CALCULATE ( [Incidencia (pp)], REMOVEFILTERS ( incidencias[codigo], incidencias[nombre] ) )

Parte de la inflación (%) = DIVIDE ( [Incidencia (pp)], [Inflación del período (%)] )

Variación de precios (%) = AVERAGE ( incidencias[variacion_pct] )

Ponderación = AVERAGE ( incidencias[ponderacion] )

Precio relativo = AVERAGE ( precios_relativos[indice_relativo] )

Atraso máximo regulados (%) =
CALCULATE (
    MIN ( precios_relativos[indice_relativo] ) - 100,
    precios_relativos[comparacion] = "Regulados/Núcleo"
)
```

`Parte de la inflación (%)` usa una proporción de 0 a 1: dale formato de porcentaje.

## 3. Páginas

Misma paleta que el respaldo en Streamlit: fondo `#0f1416`, marcas de una sola serie `#f0b43c`, categorías Núcleo `#338ced`, Regulados `#e76624`, Estacionales `#00a888` (validada para daltonismo sobre este fondo).

1. **Qué rubros empujan la inflación.** Filtros: `periodo`, `region`, `grupo`. Barras horizontales de `[Incidencia (pp)]` por `nombre`, en orden descendente; tooltip con ponderación, variación de precios y parte de la inflación. Tarjeta: `[Inflación del período (%)]`.
2. **Regulados frente a núcleo.** Visual Deneb con `powerbi/deneb_regulados_vs_nucleo.json` (campos `fecha` e `indice_relativo`; filtro a nivel de visual `comparacion = Regulados/Núcleo`). Al lado, columnas apiladas al 100 % de `[Incidencia (pp)]` por `periodo` y `nombre` con `grupo = Categoría`.
3. **Regiones.** Matriz de regiones × `periodo` con `[Inflación del período (%)]`, formato condicional de fondo divergente respecto del valor nacional.

Rotula cada visual con su técnica y su fuente en el subtítulo, por ejemplo: *Técnica: incidencia = ponderación × variación · Fuente: INDEC, IPC base dic. 2016*.

## 4. Guardar como PBIP

*Archivo → Guardar como → Proyecto de Power BI (.pbip)* dentro de `powerbi/`, para versionar el reporte y el modelo como texto. Sube a git el `.pbip` y las carpetas `.Report` y `.SemanticModel`; nunca subas `.pbi/cache.abf` ni `localSettings.json`.
