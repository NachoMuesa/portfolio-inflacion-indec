# Power BI report kit

The `.pbip` project is built in Power BI Desktop (Windows). This folder holds everything the report needs, so the build is a short, repeatable checklist.

> Status: the Deneb spec compiles with Vega-Lite 5 on the real data (119 months, minimum labeled). The DAX measures have **not been tested in Power BI Desktop yet**: validate them while building and fix this file if anything changes.

## 1. Data

Run the pipeline first (`python -m ipc.pipeline`), then load these files from `data/processed/` with *Get data → Text/CSV* (UTF-8, comma separator):

| Table | Grain | Use |
|---|---|---|
| `incidencias` | period × region × breakdown × component | page 1 (who pushes inflation), page 3 (regions) |
| `precios_relativos` | month × region × comparison | page 2 (regulated vs core) |
| `ponderaciones` | region × breakdown × component | tooltip and methodology |
| `ipc_series` | month × region × series | optional drill-through to the raw index |

No relationships are needed for the three pages below: each visual reads one table, and the slicers for `region` use *Edit interactions* or a small `Regiones` dimension table (`DISTINCT(incidencias[region])`) related one-to-many to the three tables.

## 2. Measures (DAX)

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

`Parte de la inflación (%)` uses a 0–1 ratio: format it as a percentage.

## 3. Pages

Same palette as the Streamlit fallback: background `#0f1416`, single-series marks `#f0b43c`, categories Núcleo `#338ced`, Regulados `#e76624`, Estacionales `#00a888` (validated for color blindness on this background).

1. **Qué rubros empujan la inflación.** Slicers: `periodo`, `region`, `grupo`. Horizontal bar of `[Incidencia (pp)]` by `nombre`, sorted descending; tooltip with weight, price change and share. Card: `[Inflación del período (%)]`.
2. **Regulados frente a núcleo.** Deneb visual with `powerbi/deneb_regulados_vs_nucleo.json` (fields `fecha` and `indice_relativo`; visual-level filter `comparacion = Regulados/Núcleo`). Next to it, a 100% stacked column of `[Incidencia (pp)]` by `periodo` and `nombre` with `grupo = Categoría`.
3. **Regiones.** Matrix of regions × `periodo` with `[Inflación del período (%)]`, background conditional format diverging around the national value.

Label every visual with its technique and source in the subtitle, for example: *Técnica: incidencia = ponderación × variación · Fuente: INDEC, IPC base dic. 2016*.

## 4. Save as PBIP

*File → Save as → Power BI project (.pbip)* into `powerbi/`, so the report and the model are versioned as text. Commit the `.pbip`, the `.Report` and `.SemanticModel` folders; never commit `.pbi/cache.abf` or `localSettings.json`.
