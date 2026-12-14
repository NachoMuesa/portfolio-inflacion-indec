# Reporte de Power BI: inflación por división y región

IPC de INDEC, **enero de 2023 a septiembre de 2026**, por región y división, con un ángulo: **qué divisiones subieron más o menos que el nivel general** (precios relativos) y cuántos puntos de la inflación explica cada una.

> **Estado.** El modelo semántico (TMDL), el esqueleto del reporte (4 páginas vacías) y los datos están listos. **Todavía no se abrieron en Power BI Desktop**: se generaron en Linux y se probaron con pandas y con tests. Las páginas hay que diseñarlas en Desktop (Windows). Lo que no se pudo comprobar está en [«Sin verificar»](#sin-verificar-en-power-bi-desktop).

## Qué hay en esta carpeta

| Ruta | Qué es |
|---|---|
| `inflacion.pbip` | Proyecto: se abre con Power BI Desktop |
| `inflacion.SemanticModel/` | Modelo en TMDL: 4 tablas, 3 relaciones, 22 medidas con descripción, consulta DAX de validación (`DAXQueries/Validacion.dax`) |
| `inflacion.Report/` | Reporte en formato PBIR: 4 páginas de 1280 × 720, sin visuales |
| `datos/` | Esquema en estrella en CSV (lo que carga el modelo) y `fuente.json` |
| `referencia/` | Ponderaciones oficiales de INDEC (dic. 2016) transcritas del PDF de la metodología |
| `validacion/` | Valores esperados de las medidas y contraste con las incidencias que publica INDEC |
| `tema/` | Temas de Power BI «Serie» claro y oscuro (azul `#1d4ed8` / `#7fb0ff`, Bricolage Grotesque y Martian Mono) |
| `deneb_regulados_vs_nucleo.json` | Especificación Deneb del kit anterior (regulados frente a núcleo). No forma parte de esta fase |

## Datos

Se regeneran con (de la raíz del repositorio):

```bash
set PYTHONPATH=src                 # Windows  (export PYTHONPATH=src en Linux/macOS)
python -m ipc.powerbi              # descarga el CSV de INDEC y escribe powerbi/datos/ (--offline reutiliza data/raw/)
python -m ipc.powerbi_validacion   # escribe powerbi/validacion/ y la consulta DAX
pytest
```

- **Fuente:** INDEC, IPC base dic. 2016, [`serie_ipc_divisiones.csv`](https://www.indec.gob.ar/ftp/cuadros/economia/serie_ipc_divisiones.csv) (publicado el 12/11/2026; descargado el 14/12/2026; el hash está en `datos/fuente.json`). Es el mismo archivo y la misma limpieza que usa el resto del repositorio. El archivo ya trae octubre de 2026, pero la ventana pedida termina en septiembre.
- **Ponderaciones:** de la [metodología oficial del IPC](https://www.indec.gob.ar/ftp/cuadros/economia/metodologia_ipc_nacional_2019.pdf): Cuadro 7 (divisiones por región, dic. 2016) y Cuadro 6 (peso de cada región en el gasto nacional). Se comprobó que reproducen el nivel general de cada región con un error máximo de 0,004 % (0,012 % en Noreste).
- **Esquema en estrella:**

| Tabla | Grano | Contenido |
|---|---|---|
| `Hechos_IPC` (4.095 filas) | mes × región × división (13 series, 7 regiones, 45 meses) | índice, variación mensual e interanual **publicadas** y **recalculadas**, índice del mes anterior / de hace 12 meses / de diciembre anterior (tomados del archivo completo), ponderación oficial, indicadores |
| `Dim_Fecha` (1.369 filas) | día, 2023-01-01 a 2026-09-30 | año, trimestre, mes en español con orden, año-mes; sin año fiscal. Los hechos se unen por el primer día del mes |
| `Dim_Region` (7) | región | Nacional + 6 regiones; peso regional publicado y normalizado |
| `Dim_Division` (13) | división | nivel general + 12 divisiones; nombre oficial y corto |

El total nacional **no tiene ponderación propia**: INDEC lo arma sumando los índices regionales con los pesos del Cuadro 6 (suman 1,001 por redondeo; se normalizan a 1).

## Cómo se calcula

Todas las medidas leen un **período**: el filtro de fechas (`Dim_Fecha`) define el primer y el último mes. «Índice» se lee en el último mes; las variaciones del período parten del **mes anterior al primero** (así, 2023-01 a 2026-09 mide desde dic. 2022). Si no eliges región o división, usan *Nacional* y *Nivel general*.

| Carpeta | Medidas |
|---|---|
| 1. Selección | Región activa, División activa, Fecha inicio / fin selección, Primera fecha cargada, **Última fecha disponible** |
| 2. Índice | Índice, Índice inicial del período |
| 3. Variaciones | **Variación mensual**, **interanual** (por cociente de índices), publicadas por INDEC (para controlar), interanual con `SAMEPERIODLASTYEAR` (control, desde 2024-01), **acumulada del año**, **acumulada del período** y la del nivel general |
| 4. Precios relativos | **Índice relativo al nivel general** (base 100 al inicio del período), versión en serie (base dic. 2022) para líneas, **Diferencia vs. nivel general (pp)**, **Ranking de divisiones** (`RANKX`) |
| 5. Incidencia | **Incidencia sobre el nivel general (pp)** = ponderación oficial × variación del índice de la división ÷ índice inicial del nivel general |

Cada medida tiene su descripción en el modelo (se ve al pasar el cursor sobre ella en Desktop). Los números de la incidencia nacional son una suma ponderada de las seis regiones: **INDEC no publica incidencias para el total nacional**.

## Validación (ya hecha con pandas)

`validacion/valores_esperados.csv` tiene 189 valores (5 series × 3 cortes: 2024-12, 2025-12 y 2026-09). Son los números que debe devolver Desktop. `DAXQueries/Validacion.dax` devuelve esas mismas filas desde el modelo (`id`, `medida`, `valor`).

Controles ya cumplidos:

- **Variaciones:** coinciden con las que publica INDEC en el archivo (diferencia máxima 0,05 puntos, el redondeo de un decimal). En los informes de prensa: dic. 2024 nacional 2,7 % mensual y 117,8 % interanual ([informe](https://biblioteca.indec.gob.ar/bases/minde/ipc_01_25.pdf)); sep. 2026 nacional 1,9 % y 33,4 %, y acumulado del año 23,6 % (alimentos 24,5 %, vivienda 35,6 %) ([informe](https://www.indec.gob.ar/uploads/informesdeprensa/ipc_10_268C45A9444C.pdf), Cuadros 1 a 3). El modelo da lo mismo.
- **Incidencias:** las 216 incidencias por división y región del informe de sep. 2026 (Cuadros 7, 8 y 9: mensual, acumulada desde dic. 2025 e interanual) coinciden con las calculadas con las ponderaciones oficiales, con diferencias de hasta 0,006 puntos (INDEC redondea a 2 decimales). Detalle en `validacion/contraste_incidencias_indec.csv`.
- **Suma de incidencias:** las 12 divisiones suman la variación del nivel general con un error relativo menor a 0,1 % en todas las regiones y períodos probados.

Algunos valores esperados (Nacional, divisiones 01 y 04, sep. 2026): ver el CSV completo; por ejemplo, vivienda es la división que más subió entre dic. 2022 y sep. 2026 (puesto 1 de 12) y alimentos el puesto 7.

## Páginas del reporte (a diseñar en Desktop)

Todas a 1280 × 720. Filtros comunes: región (selección única; sin elegir = Nacional) y rango de fechas (`Año-Mes`, 2023-01 a 2026-09). Subtítulo de cada visual con técnica y fuente: *«Fuente: INDEC, IPC base dic. 2016»*.

1. **Resumen.** Cuatro tarjetas del nivel general (filtro de visual `Es nivel general` = verdadero): Índice, Variación mensual, Variación interanual, Variación acumulada del año. Línea de la variación interanual por `Año-Mes`. Texto: «Última fecha disponible».
2. **Rubros.** Barras horizontales por `División (corta)` (sin nivel general) con *Variación acumulada del período*, ordenadas de mayor a menor; tooltip con Ranking e Incidencia. Al lado, barras o matriz de *Incidencia sobre el nivel general (pp)*. Cambia a una región y se ve cómo se reordenan.
3. **Precios relativos.** Líneas de *Índice relativo al nivel general (serie, base dic. 2022)* por `Año-Mes`, una línea por división (resalta las 2 o 3 que más se alejan de 100; las demás en gris). Barras con *Diferencia vs. nivel general (pp)*. Una línea de referencia en 100.
4. **Regiones (opcional).** Matriz región × división con *Variación acumulada del período* y formato condicional divergente alrededor del nivel general; la región se elige con `Dim_Region`, pero en la matriz va en filas (la medida usa la región de cada fila).

Mismo criterio que el sitio: pocas palabras, un color de señal y rojo solo para destacar; colores y tipografías en `tema/`.

## Qué tienes que hacer en Power BI Desktop (Windows)

1. Instala Power BI Desktop (versión reciente) y las fuentes *Bricolage Grotesque* y *Martian Mono* (Google Fonts, licencia OFL). Si Desktop no abre el proyecto, activa en *Opciones > Características en vista previa* el guardado en TMDL y en PBIR. TODO(Ignacio): confirma si hizo falta.
2. Abre `powerbi/inflacion.pbip`. Si pide aplicar cambios o actualizar, acepta.
3. *Inicio > Transformar datos > Administrar parámetros*: cambia `RutaDatos` por la ruta de `powerbi/datos/` en tu máquina, **terminada en \**. Cierra y aplica. Deberías ver 4 tablas cargadas (4.095 / 1.369 / 7 / 13 filas).
4. Vista de modelo: confirma las 3 relaciones (muchos a uno, un solo sentido) y que `Dim_Fecha` esté marcada como tabla de fechas (si no, *Herramientas de tabla > Marcar como tabla de fechas*, columna `Fecha`).
5. **Valida las medidas:** *Vista de consultas DAX*, abre la pestaña `Validacion` y ejecútala. Compara `valor` con `valor_esperado` de `validacion/valores_esperados.csv` (por `id` y `medida`). Tolerancia: 0,0001. Anota cualquier diferencia o error de DAX y mándamelo tal cual; no lo corrijas a ojo.
6. Importa el tema (*Vista > Temas > Examinar temas*): `tema/serie-claro.json`. Diseña las 4 páginas según la sección anterior. Título de cada página con una frase corta, sin párrafos.
7. Exporta cada tema por separado: *Archivo > Exportar > PDF* con el tema claro, cambia a `serie-oscuro.json`, vuelve a exportar. **Pásame los dos PDF**: yo los convierto a PNG/WebP (claro y oscuro, 1280 × 720) para el sitio. TODO(Ignacio): confirma si prefieres otro tamaño.
8. Guarda con *Archivo > Guardar* (se reescriben los TMDL y los JSON del reporte). Revisa el diff antes de subirlo. No subas `.pbi/cache.abf` ni `localSettings.json` (ya están en `.gitignore`).
9. Si quieres publicar el `.pbix` para descargar: *Archivo > Guardar como* `.pbix` y revisa que no contenga datos que no sean estos CSV públicos. No uses «Publicar en la web» desde ninguna cuenta del banco.

## Sin verificar en Power BI Desktop

- Que Desktop abra el `.pbip` sin quejas. El formato (PBIP + TMDL + PBIR) sigue la documentación de Microsoft y los esquemas JSON publicados (se compararon las claves de cada archivo), pero ningún Desktop lo abrió. Versiones de esquema elegidas: `definition.pbism` 4.2, `definition.pbir` 4.0, informe 3.0.0, página 2.0.0.
- La sintaxis TMDL (indentación, comillas en `formatString`, `///`, consultas M con `en-US`) y que `Dim_Fecha` se marque como tabla de fechas. El archivo `cultures/es-AR.tmdl` está mínimo.
- Las 22 medidas DAX: nunca se evaluaron en un motor DAX. Lo que sí está probado es la fórmula equivalente en pandas. Los puntos más delicados son `ALL(Dim_Region)` con transición de contexto en la incidencia nacional, `RANKX` con `DENSE` y `SAMEPERIODLASTYEAR` sobre un calendario diario.
- Que `DAXQueries/Validacion.dax` aparezca como pestaña (falta el archivo `.pbi/daxQueries.json`, que Desktop genera) y que el `UNION` de 189 filas acepte mezclar enteros y decimales. Si no aparece, pega el contenido en una pestaña nueva.
- El tema base `CY24SU10` del reporte y los temas de `tema/` (no se importaron).
- El valor por defecto de `RutaDatos` es ficticio (`C:\ruta\al\repo\powerbi\datos\`): hay que cambiarlo.
