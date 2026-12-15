# Inflación en Argentina por región y rubro

[![Publicación](https://github.com/NachoMuesa/portfolio-inflacion-indec/actions/workflows/pages.yml/badge.svg)](https://github.com/NachoMuesa/portfolio-inflacion-indec/actions/workflows/pages.yml)

> **In English:** This dashboard uses official INDEC consumer price data (Dec 2016 to Oct 2026) to show which categories and regions drive inflation in Argentina. Food and non-alcoholic beverages account for 29% of cumulative inflation from Dec 2016 to Oct 2026. Regulated prices fell to 35% below their Dec 2016 level relative to core inflation (index 64.5 in Dec 2023) and recovered it in 2024-2026 (106.0 in Oct 2026).

**Pregunta:** ¿qué rubros y qué regiones empujan la inflación, y cómo cambió el peso de los precios regulados frente a la inflación núcleo desde 2017?

**Resultado:** alimentos y bebidas explica el 29 % de la inflación acumulada entre dic. 2016 y oct. 2026. Los precios regulados llegaron a estar un 35 % por debajo de su nivel relativo frente a la inflación núcleo de dic. 2016 (índice 64,5 en dic. 2023) y lo recuperaron en 2024-2026 (106,0 en oct. 2026).

- Caso de estudio completo: https://nachomuesa.github.io/proyectos/inflacion-indec/ (resumen en [`docs/caso-de-estudio.md`](docs/caso-de-estudio.md))
- **Demo en línea, sin cuenta:** https://nachomuesa.github.io/portfolio-inflacion-indec/ (versión estática, se publica sola con cada push a `main`)
- Dashboard en Streamlit para correr localmente: `app.py`
- Reporte de Power BI (modelo TMDL, medidas DAX y datos listos; falta abrirlo en Power BI Desktop y diseñar las páginas): [`powerbi/`](powerbi/README.md)

## Datos

| | |
|---|---|
| Fuente | INDEC, Índice de precios al consumidor, base dic. 2016: [`serie_ipc_divisiones.csv`](https://www.indec.gob.ar/ftp/cuadros/economia/serie_ipc_divisiones.csv) |
| Tipo | Públicos y oficiales. Se permite su reproducción citando la fuente ([Política de difusión del INDEC](https://www.indec.gob.ar/ftp/cuadros/publicaciones/politica_difusion_indec.pdf)). |
| Período | dic. 2016 a oct. 2026, mensual, 6 regiones y total nacional |
| Procedencia | `data/processed/fuente.json` guarda URL, fecha de publicación y SHA-256 del archivo usado |

El archivo original se descarga en `data/raw/` (fuera del control de versiones). En el repositorio solo quedan las tablas procesadas.

## Cómo correrlo

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (source .venv/bin/activate en Linux/macOS)
pip install -r requirements.txt -r requirements-dev.txt

set PYTHONPATH=src                # Windows  (export PYTHONPATH=src en Linux/macOS)
python -m ipc.pipeline            # descarga, limpia y genera data/processed/
python -m ipc.pipeline --offline  # reutiliza el archivo ya descargado
pytest                            # tests de limpieza y cálculo
streamlit run app.py              # dashboard en http://localhost:8501
python -m ipc.static_site         # versión estática en site/ (abrir con python -m http.server -d site)
```

## Estructura

```text
src/ipc/download.py   descarga y registro de procedencia
src/ipc/cleaning.py   lectura y limpieza del CSV del INDEC
src/ipc/analysis.py   ponderaciones, incidencias y precios relativos
src/ipc/pipeline.py   genera las tablas de data/processed/
src/ipc/static_site.py genera la versión estática (site/) a partir de las tablas
web/                  página, estilos y JavaScript de la versión estática (Plotly.js)
app.py                dashboard Streamlit (respaldo sin cuenta de Power BI)
powerbi/              proyecto .pbip (modelo TMDL, medidas DAX, datos en estrella, valores de validación) y guía para armar el reporte
src/ipc/powerbi*.py   genera el esquema en estrella (powerbi/datos/) y los valores esperados de las medidas (powerbi/validacion/)
tests/                tests con datos sintéticos que imitan el formato del INDEC
```

## Despliegue

- **Versión estática (la demo pública):** `.github/workflows/pages.yml` corre los tests, genera `site/` desde `data/processed/` y lo publica en GitHub Pages. Los filtros se calculan en el navegador; no hay servidor ni claves.
- **Streamlit (opcional):** en Streamlit Community Cloud, conectar el repositorio y elegir `app.py` como archivo principal. No usa claves ni secretos.

## Licencia

El código está bajo licencia [MIT](LICENSE). Los datos son del INDEC y se reproducen citando la fuente.
