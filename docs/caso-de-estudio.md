# ¿Qué rubros y qué regiones empujan la inflación en Argentina?

**Resultado en una frase:** alimentos y bebidas explica el 29 % de la inflación acumulada entre dic. 2016 y oct. 2026, y los precios regulados, que llegaron a estar un 35 % atrasados frente a la inflación núcleo en dic. 2023, recuperaron todo ese atraso entre 2024 y 2026.

**Rol / Stack / Contexto:** proyecto propio, de punta a punta (datos, análisis, dashboard). Python (pandas, NumPy), Plotly (Plotly.js en la demo estática) y Streamlit, Power BI con Deneb. Datos públicos del INDEC.

## Problema y métrica de éxito

El dato mensual de inflación es un solo número. Para decidir precios, contratos o compras hace falta saber **qué hay detrás**: qué rubros aportan más puntos, si los precios regulados (tarifas, combustibles, prepagas) van adelante o atrás del resto, y cuánto se aleja cada región del promedio nacional.

Métrica de éxito: que la suma de los aportes por rubro reproduzca la inflación oficial de cada región y período. Si no cierra, el dashboard no sirve.

## Datos

- **Fuente:** INDEC, IPC base dic. 2016, archivo `serie_ipc_divisiones.csv` (publicado el 12/11/2026). Datos públicos y oficiales; reproducción permitida citando la fuente.
- **Tamaño:** 14.994 registros. 119 meses (dic. 2016 a oct. 2026), 6 regiones y el total nacional, tres aperturas: 12 divisiones, 3 categorías (estacionales, núcleo, regulados) y bienes/servicios.
- **Limitación principal:** el archivo trae índices y variaciones, **no las ponderaciones** de cada rubro, que son las que permiten calcular cuántos puntos aporta cada uno.

## Limpieza y transformación

- **Codificación:** el archivo está en Latin-1, no en UTF-8. Leerlo como UTF-8 rompe los nombres con acentos (Educación, Comunicación).
- **Números:** coma decimal y el texto `NA` para valores faltantes (la primera variación mensual e interanual de cada serie).
- **Etiquetas:** las filas de categorías y de bienes/servicios llegan con la descripción vacía; el nombre está en el código (`Núcleo`, `Regulados`, `B`, `S`). Se mapean a etiquetas legibles y el pipeline falla si aparece un código sin etiqueta, en lugar de dejar un hueco silencioso.
- **Nivel general separado:** el código `0` va en su propio grupo para que nunca se sume con sus partes.
- **Control de consistencia:** la variación mensual publicada coincide con la calculada desde el índice (diferencia máxima 0,07 puntos, por redondeo).

## Análisis

**Recuperar las ponderaciones.** El IPC base dic. 2016 es un índice de canasta fija: en cada región, el nivel general es la suma ponderada de sus rubros. Con 119 meses y 12 rubros, mínimos cuadrados recupera esas ponderaciones. En las seis regiones el ajuste es exacto (error menor a 0,01 %, salvo Patagonia con 0,08 %). El total nacional lo construye el INDEC agregando regiones, así que ahí las ponderaciones son una aproximación (error máximo 0,2 % sobre el nivel general) y el dashboard lo avisa.

**Incidencia.** Con las ponderaciones, el aporte de cada rubro entre dos meses es `ponderación × (índice final − índice inicial) / nivel general inicial`. En las regiones, la suma de los aportes reproduce la inflación oficial con un error máximo de 0,0001 puntos. Por ejemplo, la inflación nacional de 2023 da 211,4 %, igual al dato publicado.

**Precio relativo.** Índice de regulados dividido por el de núcleo, con base 100 en dic. 2016: debajo de 100, los regulados se atrasaron.

## Resultado y recomendación

- **Rubros:** alimentos y bebidas es el primer aporte todos los años y explica el 29,0 % de la inflación acumulada (pesa cerca del 27 % de la canasta nacional). Le siguen transporte (11,8 %), vivienda y servicios públicos (11,1 %) y restaurantes y hoteles (10,9 %).
- **Regulados frente a núcleo:** los regulados estaban un 21 % por encima en abr. 2018, cayeron hasta un 35 % por debajo en dic. 2023 y se dispararon en 2024 (+205,9 % frente a +105,5 % de la núcleo). En oct. 2026 están un 6 % por encima del nivel de 2016. Su parte en la inflación anual pasó de 9,5 % en 2020 a 25,3 % en 2024 y 27,8 % en 2026 (enero a octubre).
- **Regiones:** en el acumulado de casi diez años las regiones terminan cerca (entre 12.645 % y 12.782 %), pero en un año puntual se separan: en 2024 Patagonia tuvo 124,7 % y Noreste 103,9 %, casi 21 puntos de diferencia.

**Recomendación (inferencia a partir de los datos, no de una evaluación de casos reales):** quien actualiza precios o contratos con el IPC nacional debería mirar también la región y separar núcleo de regulados. Un atraso grande de los regulados, como el de 2023, anticipa saltos bruscos cuando se corrigen, y en años de ajuste el índice nacional puede quedar lejos de la región propia.

## Desafíos y decisiones

- **Ponderaciones ausentes:** en lugar de copiar ponderaciones de un documento metodológico, se recuperan de los propios datos y se publica el error de ajuste. Así el método se puede verificar con los mismos archivos.
- **Total nacional aproximado:** se decidió mostrarlo igual, porque es la vista más consultada, con un aviso visible en el gráfico y en la metodología.
- **Tests sin datos reales:** los tests usan un CSV sintético con el mismo formato que el del INDEC (Latin-1, coma decimal, etiquetas en el código) y ponderaciones conocidas, para comprobar que el método las recupera y que los aportes suman la inflación total.
- **Ejes de años:** en Plotly, períodos como "2017" se leían como números y desaparecían columnas; se forzó un eje de categorías.

## Qué haría distinto

- Sumar las aperturas más finas (`serie_ipc_aperturas.csv`) para ver qué hay dentro de vivienda y transporte (tarifas, combustibles).
- Contrastar las ponderaciones recuperadas con las publicadas por el INDEC en su metodología.
- Revisar el empalme cuando el INDEC publique un IPC con una canasta nueva: el método de canasta fija dejaría de valer entre bases.

## Links

Demo: https://nachomuesa.github.io/portfolio-inflacion-indec/ · Código: https://github.com/NachoMuesa/portfolio-inflacion-indec
