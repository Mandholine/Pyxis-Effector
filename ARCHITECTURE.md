# ARCHITECTURE — Arquitectura Clean Architecture de Pyxis Effector

> **Destinatarios:** Equipo de desarrollo de la API local y desarrolladores del núcleo de Pyxis Effector.
> **Complemento obligatorio:** [`API_CONTRACT_REGISTRY.md`](./API_CONTRACT_REGISTRY.md) (catálogo de endpoints REST, eventos push, puertos de Shell y protocolo IPC con Aegisub).

---

## 1. Principio Rector: The Clean Architecture y la Regla de Dependencia

Pyxis Effector es una **aplicación local de escritorio** integrada con Aegisub. Su interfaz gráfica se renderiza localmente con HTML/JS dentro de una ventana nativa (`PyxisNodes/ui/`), pero no es una aplicación web pública: todo el tráfico ocurre en bucle local (`127.0.0.1`).

El código fuente dentro de `PyxisNodes/src/` sigue **The Clean Architecture** (Robert C. Martin): las dependencias de código fuente apuntan **exclusivamente hacia adentro** (de mecanismos externos hacia políticas de alto nivel). Ninguna capa interna puede importar ni conocer nombres declarados en una capa externa.

```mermaid
flowchart TB
    subgraph L4["Capa 4: Frameworks, Drivers e Interfaz Local (Detalles Externos)"]
        UI["PyxisNodes/ui/ (Interfaz gráfica local de escritorio: LiteGraph, Ace, ArtPlayer, JASSUB)"]
        APIC["PyxisNodes/ui/api_client.js (Adaptador único de transporte del cliente UI)"]
        SHELL["src/shell/ (PyWebViewHost, Win32Hooks, DialogProvider, EventSink, OsShell)"]
        INFRA["src/infrastructure/ (Paths XDG/OS, FFmpeg, Potrace, FreeType, OpenCL, Libass, TemplateStore)"]
        LUA["Pyxis_engine.lua (Puente externo de Aegisub)"]
        UI --> APIC
    end

    subgraph L3["Capa 3: Interface Adapters — Espacio de Trabajo del Equipo de API"]
        API["src/api/ (contracts.py, facade.py, ipc_server.py + futuro servidor HTTP/WS)"]
        APIC <-->|"Actual: pywebview / Futuro: HTTP REST + WS en 127.0.0.1"| API
        LUA <-->|"CLI + archivos temporales / HTTP IPC local"| API
        SHELL -->|"Implementa puertos e inyecta adaptadores"| API
    end

    subgraph L2["Capa 2: Application Business Rules / Use Cases (Pure Python)"]
        PORTS["src/services/interfaces.py (Puertos de Salida: IEventSink, IDialogProvider, IOsShell)"]
        SVC["src/services/ (18 servicios de casos de uso: GraphService, SessionService, MediaPipelineService, ...)"]
        API --> SVC
        SVC --> PORTS
        SHELL -.->|"Inversión de Dependencias (DIP)"| PORTS
    end

    subgraph L1["Capa 1: Entities & Computational Domain (Núcleo Puro)"]
        DOM["src/domain/ (ASS models, parser, Karaskel, Clipper2, StringEvaluator, NodeValidator, GraphEngine, nodes/)"]
        SVC --> DOM
    end
```

---

## 2. Mapa de Directorios (`PyxisNodes/`)

La raíz de `PyxisNodes/src/` contiene únicamente el **Composition Root** (`main.py`), la fuente única de versión (`version.py`) y los **5 paquetes de capa**:

```text
PyxisNodes/
├── main.py                        # Puente raíz de compatibilidad -> src/main.py
├── pyxis_daemon.py                # Puente raíz de compatibilidad -> src/api/ipc_server.py
├── ui/                            # Cliente de interfaz gráfica local de escritorio (antes web/)
│   ├── api_client.js              # Adaptador único de comunicación con el backend
│   ├── index.html                 # Punto de entrada de la interfaz local
│   ├── nodes/                     # Renderizado de nodos en el lienzo LiteGraph
│   └── ...                        # Controladores de UI, temas, i18n y visor de preview
├── docs/                          # Manual de usuario (es/ y en/)
├── bin/                           # Binarios nativos (ffmpeg, potrace, libass_profiler)
├── templates/                     # Plantillas de grafos incorporadas
└── src/
    ├── main.py                    # Composition Root: ensambla capas e inicia la aplicación
    ├── version.py                 # SSOT de versión y token de sesión (PYXIS_CLIENT_AUTH)
    ├── domain/                    # CAPA 1: Entidades, modelos ASS, motor DAG, evaluador, linter y nodos
    │   ├── engine/                # Contexto reactivo, tokenizador ASS, registro O(1) y handlers
    │   └── nodes/                 # Implementación de las categorías canónicas de nodos
    ├── services/                  # CAPA 2: Casos de uso (18 servicios) + interfaces.py (Puertos)
    ├── api/                       # CAPA 3: Contratos REST/WS, fachada PyxisAPI y servidor IPC local
    │   ├── contracts.py           # Especificación tipada de endpoints, eventos y diálogos
    │   ├── facade.py              # Fachada PyxisAPI que delega en Capa 2
    │   └── ipc_server.py          # Servidor HTTP IPC local (:28723) para Aegisub y streaming de medios
    ├── infrastructure/            # CAPA 4A: Gateways OS, fuentes, audio, GPU, FFmpeg, Potrace y disco
    └── shell/                     # CAPA 4B: Ventana PyWebView, Win32 hooks, diálogos nativos y EventSink
```

---

## 3. Regla de Dependencia y Guardas Automáticas

Las dependencias permitidas y prohibidas entre paquetes de `PyxisNodes/src/` se resumen en la siguiente matriz:

| Capa / Paquete | Puede importar | Prohibido importar |
| :--- | :--- | :--- |
| **`src/domain/`** (Capa 1) | Stdlib, `version`, `domain.*` y gateways de bajo nivel en `infrastructure.*` | `services`, `api`, `shell`, `webview`, `tkinter` |
| **`src/services/`** (Capa 2) | Stdlib, `version`, `domain.*`, `infrastructure.*`, `services.*` | `api`, `shell`, `webview`, `tkinter` |
| **`src/infrastructure/`** (Capa 4A) | Stdlib, `version`, `infrastructure.*` y modelos de `domain.*` | `services`, `api`, `shell`, `webview`, `tkinter` |
| **`src/api/`** (Capa 3) | `version`, `services.*`, `domain.*`, `infrastructure.*`, `api.*` | Acoplamiento directo a `webview`/`tkinter` en `contracts.py` e `ipc_server.py` |
| **`src/shell/`** (Capa 4B) | `version`, `services.interfaces`, `services.config_service`, `infrastructure.*`, `api.ipc_server`, `webview`, `tkinter` | Lógica de negocio o evaluación de grafos |
| **`src/main.py`** (Composition Root) | Ensambla todas las capas al arranque | Lógica de negocio o endpoints |

Estas fronteras están protegidas automáticamente mediante análisis AST en [`tests/architecture/test_layer_boundaries.py`](./tests/architecture/test_layer_boundaries.py):

```bash
python run_tests.py --suite architecture
```

La suite falla automáticamente si:
* Un módulo de `domain/`, `services/` o `infrastructure/` importa una capa externa prohibida.
* Aparecen imports de `webview` o `tkinter` fuera de `src/shell/` y `src/main.py`.
* Aparecen módulos sueltos en la raíz de `PyxisNodes/src/` fuera del Composition Root y las 5 capas.
* Algún archivo en `PyxisNodes/ui/` (fuera de `ui/api_client.js` y `ui/libs/`) referencia `pywebview` directamente.
* Algún contrato de `src/api/contracts.py` pierde paridad con `PyxisAPI`, `ui/api_client.js` o `API_CONTRACT_REGISTRY.md`.

---

## 4. Guía Rápida para el Equipo de Desarrollo de la API

### Dónde trabajar

1. **`PyxisNodes/src/api/` (Capa 3):**
   * Leer [`src/api/contracts.py`](./PyxisNodes/src/api/contracts.py) y [`API_CONTRACT_REGISTRY.md`](./API_CONTRACT_REGISTRY.md) como fuente de verdad de rutas `/api/v1/...`, payloads, eventos push y cabecera `X-Pyxis-Client-Auth`.
   * Montar el router HTTP REST + WebSocket local en `127.0.0.1` invocando los **18 servicios puros** de `src/services/` (o reutilizando la composición ya cableada en `src/api/facade.py`).
   * Integrar o ampliar `src/api/ipc_server.py` preservando los endpoints actuales de Aegisub y streaming binario (`/status`, `/reopen`, `/shutdown`, `/media_file`, `/bg_media/{filename}`).
2. **Inversión de Dependencias (`src/services/interfaces.py`):**
   * Para eventos push (`generation.progress`, `preview.progress`, `preview.loading`, `ui.zoom`, `session.suspended`, `session.reopened`), implementar `IEventSink` con un adaptador WebSocket/SSE en `src/api/` sin modificar ningún servicio de Capa 2.
   * Para flujos con selector nativo de archivos (`requires_shell_dialog=True` en `contracts.py`), mantener la separación entre el diálogo en `IDialogProvider` (`src/shell/`) y el método puro del servicio que recibe la ruta resuelta.
3. **Conmutación del Cliente UI (`PyxisNodes/ui/api_client.js`):**
   * Cuando el transporte HTTP + WebSocket esté operativo, solo es necesario actualizar el adaptador interno de `PyxisNodes/ui/api_client.js`. Los demás módulos de `PyxisNodes/ui/` no conocen el transporte subyacente.

### Qué NO modificar durante el desarrollo de la API

* **`PyxisNodes/src/domain/`:** Motor de grafos, nodos, evaluador de expresiones y linter.
* **`PyxisNodes/src/infrastructure/`:** Drivers de fuentes, FFmpeg, Potrace, OpenCL y persistencia.
* **`PyxisNodes/ui/` (salvo `ui/api_client.js`):** Lienzo LiteGraph, editores, temas, internacionalización y reproductor local.

### Validación obligatoria tras cada cambio

```bash
python run_tests.py --suite all
```

Suites modulares disponibles: `--suite architecture`, `--suite api`, `--suite services`, `--suite shell`, `--suite frontend`, `--suite core`, `--suite nodes`.
