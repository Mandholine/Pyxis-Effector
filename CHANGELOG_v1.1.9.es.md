# Pyxis Effector v1.1.9 (Beta) — Resumen de Cambios

Esta versión consolida la arquitectura modular, incorpora nuevos nodos vectoriales y cinemáticos principales (`Shape/Reveal`, `Functions/Move by Shadtrick`, `Functions/Colorset`), añade plegado de subárboles y pestañas por salida en el visor, mejora el kerning OpenType y la paridad de identidad de fuentes, e introduce importantes avances en rendimiento y estabilidad.

### Nuevos Nodos y Funcionalidades
* **`Shape/Reveal` (nuevo nodo):** Revelado progresivo sin estado de formas rellenas gobernado por `Progress (t)` (`0.0`–`1.0`) y ajustado al área real de la tinta. Incluye 13 motores de revelado (`wipe`, `split_center`, `blinds`, `radial`, `clock`, `shaped_iris`, `ink_drops`, `noise_dissolve`, `halftone`, `blocks`, `voronoi`, `brush_path`, `islands`), 7 estilos de borde (`clean`, `wave`, `zigzag`, `jagged`, `brush`, `burn`, `pixel_steps`), salida con curvas Bézier cúbicas por defecto (`subdivs = 0`), modo `Onepath` / `Subpaths` con `Offset` con signo en los 8 motores multi-pieza, anclajes geométricos (`center`, `origin`, `relative`, `absolute`), modos de salida `clip`/`iclip`/`shape` y acciones `draw`/`erase`.
* **`Functions/Move by Shadtrick` (nuevo nodo):** Generador de movimiento por canal de sombra (`\xshad`/`\yshad`) compatible de forma nativa con `Basics/Builder`, `\pos`, `\move`, cualquier alineación `\an1..\an9` y máscaras `\clip`/`\iclip`. Incluye 3 modos (`advanced`, `trajectory`, `jitter`), protección anti-parpadeo `(0, 0)` configurable (`min_shad`), iteradores dedicados (`sh_i`, `sh_n`), opción `Close Path` y encadenado universal.
* **`Functions/Colorset` (nuevo nodo):** Permite programar cambios globales de color según el tiempo absoluto del video (`H:MM:SS.mmm`) con filas dinámicas expansibles, suavizado de transición (`\t`) o cortes duros, entradas opcionales de color ASS por fila y un selector cíclico de etiquetas (`Tag:`) compatible con Dark Tags.
* **Plegado de subárbol e interruptor de generación en `System/Output`:** Nuevo interruptor independiente de generación (`enabled`, sin afectar a `System/Previewer`) y plegado magnético del subárbol exclusivo aguas arriba de cada `Output` (`tree_folded`) para mantener ordenados los grafos grandes.
* **Pestañas por salida en `System/Previewer`:** Pestañas desplegables por cada `System/Output` conectado con 4 niveles visuales claros (`ON`/`OFF` y hover) y colores de acento anclados al tema activo, permitiendo alternar salidas en previsualización sin disparar refrescos automáticos.
* **`Shape/Transform` — modo `distort3` y nuevos interpoladores (`interp_mode`):**
  * Morphing vectorial bidireccional con partición multi-pieza automática (Voronoi guiado por centroides por defecto, cualquiera de los 23 motores de corte de `Slicer` o el nuevo motor geodésico `path_segments` que sigue el trazado interno preservando huecos).
  * Selector cíclico `interp_mode` en `distort`, `distort2` y `distort3` con 5 modos: `linear`, `rigid_blend`, `intrinsic`, `arap` y `sdf`.
* **`Functions/Particles` — Filtrado de huecos (`Ignore Holes`):** Nueva casilla `outer_only` en el modo `outline` que excluye huecos internos (como los ojales de `o`, `e` o `B`) mediante contención real punto-en-polígono, preservando islas anidadas dentro de un hueco (por ejemplo, una letra dentro de un marco).
* **`Functions/Tag Oscillator` — `Custom Trans In Mid` y mejoras de flujo:** Nuevo campo libre para insertar bloques `\t(t1, t2, ...)` intermedios cortando la onda en `t1` y reanudándola sincronizada desde `t2`, `Seq Offset` visible en todos los modos, transición continua automática cuando `trans_ms` está vacío y soporte para múltiples intervalos en lista (`Start Time`/`End Time`).
* **Modo de arrastre de lienzo (Mac/tableta):** Nuevo botón en la barra flotante para alternar entre selección por recuadro y paneo con clic izquierdo, conservando la preferencia entre sesiones.

### Mejoras en Nodos Existentes
* **Trilogía de movimiento (`Move by Return`, `Move by Tags`, `Move by Shadtrick`):**
  * Rediseño completo con modos canónicos `advanced`, `trajectory` y `jitter`, filas dinámicas `\t` con `extra_tags`, dualidad `Step`/`Points`, opción `Close Path`, recorte automático de transiciones sub-fotograma según el framerate del video y composición/encadenado universal sobre un único marco o pivote.
  * En `Move by Tags`: compensación automática de alineación real (`\an` -> `\an7`) para coordenadas negativas sin desplazar el texto y eliminación de la zona muerta vertical en `libass`/VSFilter.
* **`Basics/Builder`:** Paridad completa de tags embebidos en modo `text`, evaluación diferida de `Output.Tags` por `bu_i` respetando la precedencia (`Output.Tags > Builder.Tags > In1..InN`) y protección de pivote único al combinarse con `Move by Tags`.
* **Sistema de anclajes y `\clip`/`\iclip`:**
  * `Shape/Union & Divide` unificado bajo anclaje dual (`piece` en `divide`/`subpaths`, `shape` en `union`) con soporte de `origin_align` y variables `d_x`/`d_y`.
  * Salidas `\clip`/`\iclip` posicionadas automáticamente en coordenadas absolutas de pantalla coincidentes con la alineación activa (`Slicer`, `Clipper`, `Concentric Borders`, `Multi`).
  * `Shape/Clipper` utiliza ahora `relative` por defecto para preservar la línea base tipográfica.
* **Variables de posición e índices:**
  * Expuestas las variables `s_x`/`s_y`, `d_x`/`d_y`, `a_x`/`a_y`, `p_x`/`p_y`, `ip_x`/`ip_y` y `tp_x`/`tp_y` en generadores vectoriales y de partículas.
  * Soporte del índice `n` (último elemento) en listas de unidades, `word.syls` deduplicado/ordenado y propiedades agregadas (`char.n`, `word.n`, `syl.n`).
* **`Variables/Define Vars` y expresiones:** Puertos universales `In`/`Out` para inyectar variables en cualquier punto del grafo, soporte multiargumento en `Re(...)` / `by.<iter>.Re(...)` y resolución directa de variables en campos inline desconectados.
* **`Shape/Library`:** Todas las 80 primitivas vectoriales están ahora centradas exactamente en `(0, 0)`.

### Rendimiento y Estabilidad
* **Planificador paralelo adaptativo de 4 niveles:** Paralelización automática por línea, por unidad (`char`/`syl`/`word`) o por iteraciones de `MaxLoop`/`FBF` con ordenamiento determinista bit a bit.
* **Aborto temprano de 4 capas:** Omite procesamiento innecesario cuando `Output.Return` queda vacío o cualquier `MaxLoop` evalúa a `<= 0` iteraciones.
* **Cachés de geometría y trazos:** Optimizaciones en Voronoi, `Shape/Manipulator`, `Shape/Transform`, `Shape/Stroke` (de ~1 l/s a >70 l/s en animaciones `Walker -> Stroke`) y en el evaluador de expresiones.
* **Tipografía multiplataforma, kerning OpenType `GPOS` e identidad de fuentes:** Escalado SFNT unificado, paridad de kerning sub-píxel (`Kerning: yes/no`) y resolución determinista de colisiones de fuentes entre Windows (GDI), Linux y macOS (FreeType).
* **Metadatos centralizados de proyecto y medios:** Gestión unificada de metadatos de video, audio y guion entre sesiones activas de Aegisub, generación final, Previewer y Modo Base autónomo.
* **Estabilidad y respuesta en Windows:** Corregidas fugas de handles de fuentes e iconos que afectaban capturas de pantalla y WebView2, desactivado el power throttling de Windows en procesos en segundo plano y eliminado el parpadeo del cursor ocupado al pre-calentar los workers al abrir la ventana.

### Interfaz y Experiencia de Usuario
* **Arquitectura de interfaz unificada:** Refactorización interna de todas las interfaces de nodos compartiendo un kit común de controles, editores y renderizado, manteniendo intacta la identidad visual de cada nodo y protegiendo la edición de campos (`Float32Array` y `onblur`).
* **Zoom persistente de interfaz:** Escala `ui_zoom` guardada entre sesiones con atajos `Ctrl + +`/`-`/`0` y bloqueo contra zoom accidental.
* **Editores inline y autocompletado:** Ajuste de línea por unidades lógicas con protección de rendimiento para formas muy grandes (>4,000 caracteres), desactivación global de autocompletado/corrector del navegador y sincronización de scroll en `Define Vars`.
* **Visores integrados y manual:** Barra de herramientas unificada con scrubber de 24 px, tooltips con retardo de 1 s y atajo global `Ctrl+E` para restablecer la vista y el encuadre en el Previewer.
* **Redimensionamiento respetado:** Editar campos de texto o ajustar `MaxLoop` ya no reinicia el tamaño manual asignado al nodo.

### Corrección de Errores
* Corregida la poda prematura de `Basics/Only` cuando la condición depende de coordenadas o iteradores de sub-bucle después de `Functions/Particles`.
* Corregido el conteo de filas de tiempo en `Traj. + Advanced` cuando las coordenadas contienen expresiones con comas.
* Corregido el arrastre de la barra de desplazamiento en `String`, `Number` y `Define Vars`.
* Corregida la inyección falsa de `\p1` antes de texto normal al combinar `Move by Tags` con `Basics/Builder`.
* Corregidos tooltips nativos duplicados en la consola F1 y el Previewer, así como el cierre del visor de ayuda cuando está minimizado.
* Corregida la deselección accidental al arrastrar con la herramienta de mano y los errores de arrastre al deseleccionar nodos en LiteGraph.
* Corregidos errores de guardado/procesamiento en `cleanup-temp` y `process_graph`, y silenciado el exceso de registros HTTP de sondeo en consola.

### Avisos de Compatibilidad
* **`Functions/Particles`:** El modo `outline_v2` pasó a llamarse **`outline`** y se eliminó el modo redundante **`border`** (reemplazado por la casilla **`Ignore Holes`** / `outer_only` dentro de `outline`).
* **Renombres canónicos:** `Functions/Move Text` pasó a llamarse **`Functions/Move by Return`** y `Functions/Move Tag` pasó a llamarse **`Functions/Move by Tags`**, eliminando sus nombres y parámetros anteriores (`shadtrick`, `waypoints` y `anchor` en dichos nodos).
* **`Variables/Define Vars`:** Las cadenas de texto y tags ahora requieren comillas estilo Python (sin cambios en `Basics/String`).
* **CI/Build:** `workflow_dispatch` incluye ahora el selector opcional de plataforma (`all`, `win64`, `linux64`, `linux-arm64`, `macos-arm64`, `macos-x64`) para compilar artefactos de prueba bajo demanda sin crear Releases ni consumir minutos innecesarios.
