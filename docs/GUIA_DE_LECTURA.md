# Guía de lectura del código

Esta guía te lleva por el proyecto **en el orden en que conviene leerlo**, explicando qué
hace cada archivo y qué debes buscar en él. No hace falta leer todo de una vez: cada etapa
se puede hacer en una sesión corta.

Para una vista más técnica y compacta, ver [ARCHITECTURE.md](ARCHITECTURE.md).

## Cómo usar esta guía

1. Lee las etapas **en orden**. Cada una usa lo aprendido en la anterior.
2. Abre el archivo indicado y léelo con la guía al lado. Los archivos están bien comentados
   (docstrings en Python, TSDoc en TypeScript): lee esos comentarios, explican el *por qué*.
3. Al final de cada etapa hay un **ejercicio**. Hazlo, es lo que fija el conocimiento.
4. Con la app corriendo, abre http://localhost:8000/docs. Es la documentación interactiva
   de la API: ahí puedes probar cada endpoint sin escribir código.

## El mapa mental (léelo primero)

```
Navegador (React)  ──/api/...──▶  Backend (FastAPI)  ──▶  Base de datos (SQLite)
   lo que ves                      la lógica              dónde se guardan los datos
                                        │
                                        └──▶ DeepSeek (IA), Gmail, Tectonic (PDF)
```

Cada vez que haces algo en la pantalla ocurre esta cadena:

1. Un **componente** de React (`pages/`) reacciona a tu clic.
2. Llama a un **hook** de `frontend/src/api/`, que hace un `fetch` a `/api/...`.
3. Vite reenvía esa petición al backend (puerto 8000).
4. Un **router** (`backend/app/api/`) recibe la petición y la valida.
5. El router llama a un **servicio** (`backend/app/services/`), donde está la lógica.
6. El servicio usa **`Database`** (SQL) y/o el paquete **`ai/`** (IA, Gmail, PDF).
7. La respuesta vuelve por el mismo camino y React actualiza la pantalla.

Si recuerdas solo una cosa: **router → servicio → base de datos / IA**. Esa dirección nunca
se invierte.

## Conceptos previos (si alguno te suena nuevo, búscalo antes)

| Concepto | En una frase |
|---|---|
| API REST | El backend expone "direcciones" (`GET /api/applications`) que el frontend consulta. |
| JSON | Formato de texto para intercambiar datos: `{"company": "Acme"}`. |
| Verbos HTTP | `GET` leer, `POST` crear, `PUT` reemplazar, `DELETE` borrar. |
| Códigos de estado | `200` ok, `201` creado, `204` ok sin contenido, `404` no existe, `400` petición mala, `502` falló un servicio externo. |
| Hilo (thread) | Una tarea que corre en paralelo al resto del programa. |
| SQL | Lenguaje para pedirle cosas a la base de datos (`SELECT`, `INSERT`...). |
| Componente React | Una función que devuelve trozos de pantalla (JSX). |
| Hook | Función de React que empieza por `use` y da capacidades a un componente (`useState`, `useQuery`). |

---

## Etapa 1 · La puerta de entrada del backend

**Archivos:** [backend/app/main.py](../backend/app/main.py) y [backend/app/deps.py](../backend/app/deps.py)
(son muy cortos, 32 y 17 líneas).

**Qué hace `main.py`:**
- Crea la aplicación FastAPI (`app = FastAPI(...)`). Esa variable es lo que ejecuta
  `uvicorn backend.app.main:app`.
- Añade **CORS**: una regla del navegador que decide qué páginas pueden llamar a esta API.
  Aquí solo se permite `http://localhost:5173`, el frontend.
- Registra los 5 routers con `include_router`. Es como conectar cada sección de la app.
- Define `/api/health`, un endpoint mínimo que solo responde "ok". El launcher lo usa para
  saber si el backend ya arrancó.

**Qué hace `deps.py`:** entrega la conexión a la base de datos (`get_db`). La crea la primera
vez que se necesita y la reutiliza después. Los routers la piden con `Depends(get_db)`: eso
se llama *inyección de dependencias* y evita crear conexiones por todas partes.

**Ejercicio:** abre http://localhost:8000/api/health en el navegador. Luego abre `/docs` y
cuenta cuántos endpoints aparecen agrupados por router.

---

## Etapa 2 · Un flujo completo: las postulaciones

Aquí lees **un recorrido de principio a fin** con el ejemplo más simple. Todo lo demás del
proyecto sigue el mismo patrón. Lee en este orden:

### 2.1 El esquema (la "forma" de los datos)
[backend/app/schemas/application.py](../backend/app/schemas/application.py)

Son clases **Pydantic**. Definen qué campos tiene una postulación y de qué tipo. FastAPI las
usa para:
- **Validar** lo que llega (si falta `company`, responde error automáticamente).
- **Dar forma** a lo que sale (`response_model=ApplicationOut`).

Fíjate en `APPLICATION_STATUSES` (los 5 estados posibles) y en la diferencia entre
`ApplicationOut` (lo que se devuelve), `ApplicationCreate` y `ApplicationUpdate` (lo que se
recibe).

### 2.2 El router (recibe la petición)
[backend/app/api/applications.py](../backend/app/api/applications.py)

Cada función con `@router.get/post/put/delete` es un endpoint. Observa:
- Su trabajo es **solo** recibir, validar y traducir errores a códigos HTTP
  (`HTTPException(404)`). No contiene SQL ni lógica de negocio.
- `Form(...)` y `File(...)`: así llegan datos de formularios con archivos adjuntos.
- `Depends(get_db)`: la conexión a la base de datos.
- Los 400 (entrada mala) y 502 (falló DeepSeek) en `/analyze`.

### 2.3 El servicio (la lógica)
[backend/app/services/application_service.py](../backend/app/services/application_service.py)

Aquí está lo que "realmente hace" la app con las postulaciones:
- `create_application`: guarda el archivo del CV en `storage/resumes/`, inserta una fila en
  `resumes`, luego inserta la postulación enlazada a ese CV.
- `_store_resume_file`: pone un prefijo único al nombre del archivo y usa solo el nombre
  base, lo que bloquea intentos de escribir fuera de la carpeta (`../`).
- `delete_application` + `_delete_resume_if_unused`: al borrar una postulación, borra su CV
  **solo si nadie más lo usa**.
- `_normalize`: convierte `NULL` en `""` para filas de versiones antiguas.

### 2.4 El SQL
[Database/queries.py](../Database/queries.py)

Todas las consultas SQL están aquí como constantes de texto (`INSERT_APPLICATION`,
`GET_ALL_APPLICATIONS`...). Los `%s` son huecos que se rellenan con valores de forma segura
(esto evita la *inyección SQL*). Nunca se pega texto del usuario directamente en el SQL.

### 2.5 La clase que ejecuta el SQL
[Database/database.py](../Database/database.py)

Es el archivo más largo del paquete. Léelo en este orden:
1. Docstring inicial: explica el plan PostgreSQL → SQLite.
2. `class Database.__init__`: intenta PostgreSQL (2 s de espera) y si falla abre SQLite.
3. `ensure_schema`: crea las tablas si no existen y aplica cambios de columnas. Corre en
   cada arranque.
4. `fetch_all`, `fetch_one`, `execute`, `execute_returning`: los 4 métodos que usan los
   servicios. Casi todo pasa por ellos.
5. Los métodos que traducen SQL para SQLite (`%s` → `?`, `NOW()` →
   `CURRENT_TIMESTAMP`, fechas a texto y de vuelta).

**Ejercicio:** en `/docs`, ejecuta `GET /api/applications` y compara la respuesta con
`ApplicationOut`. Luego busca en `queries.py` la consulta `GET_ALL_APPLICATIONS` y localiza
de dónde sale cada campo.

---

## Etapa 3 · El frontend: cómo arranca y cómo habla con el backend

### 3.1 Arranque
- [frontend/index.html](../frontend/index.html): la única página HTML. Tiene un `<div id="root">`.
- [frontend/src/main.tsx](../frontend/src/main.tsx): le dice a React "dibuja `<App />` dentro de `#root`".
- [frontend/src/App.tsx](../frontend/src/App.tsx): define las **rutas** (qué página se ve en cada URL) y
  envuelve todo con `QueryClientProvider` (activa React Query) y `BrowserRouter` (activa la
  navegación). `AppShell` es el marco común (menú superior) y las páginas se dibujan dentro.
- [frontend/vite.config.ts](../frontend/vite.config.ts): activa React y Tailwind, y la línea clave:
  `'/api': 'http://127.0.0.1:8000'`. Así el frontend llama a `/api/...` y Vite lo reenvía al
  backend.

### 3.2 Hablar con el backend
- [frontend/src/api/client.ts](../frontend/src/api/client.ts): dos funciones, `apiFetch` (JSON) y
  `apiPostForm` (archivos), y la clase `ApiError`. Convierte los errores de FastAPI
  (`{"detail": "..."}`) en mensajes que la pantalla puede mostrar.
- [frontend/src/api/applications.ts](../frontend/src/api/applications.ts): un hook por operación.
  - `useQuery` = **leer** datos (con caché y recarga automática).
  - `useMutation` = **cambiar** datos (crear, editar, borrar).
  - `invalidateQueries(['applications'])` tras cada cambio hace que la tabla se refresque
    sola. Es la idea más importante de este archivo.
- [frontend/src/types/application.ts](../frontend/src/types/application.ts): los tipos TypeScript que
  reflejan los esquemas Pydantic del backend.

### 3.3 Una página real
[frontend/src/pages/applications/ApplicationsPage.tsx](../frontend/src/pages/applications/ApplicationsPage.tsx)
(70 líneas). Fíjate en:
- `useApplications()` entrega `data`, `isLoading` e `isError`: las tres pantallas posibles.
- `useState` para el texto de búsqueda y las filas expandidas.
- El `useEffect` que abre una fila concreta si la URL trae `?id=...` (enlace profundo).
- Cómo delega el dibujo de la tabla a `ApplicationsTable.tsx` y recibe eventos de vuelta.

Luego lee [ApplicationsTable.tsx](../frontend/src/pages/applications/ApplicationsTable.tsx) y
[ApplicationEditor.tsx](../frontend/src/pages/applications/ApplicationEditor.tsx) (el formulario de edición).

**Ejercicio:** pon un `console.log` en `ApplicationsPage` y edita una postulación. Observa
cuántas veces se vuelve a dibujar y por qué (pista: `invalidateQueries`).

---

## Etapa 4 · Trazar una petición completa (el ejercicio central)

Haz este recorrido con el navegador abierto en la página **Applications**, F12 → pestaña
**Network**:

1. Recarga la página. Verás `GET /api/applications`.
2. Localiza el código que la origina: `ApplicationsPage` → `useApplications` →
   `fetchApplications` → `apiFetch`.
3. Sigue el rastro en el backend: `vite.config.ts` (proxy) → `main.py` → router
   `list_applications` → `application_service.list_applications` → `queries.GET_ALL_APPLICATIONS`
   → `Database.fetch_all`.
4. Repite con **borrar** una postulación (usa una de prueba): `DELETE /api/applications/{id}`.

Si puedes explicar este camino con tus palabras, entiendes el 70 % de la arquitectura.

---

## Etapa 5 · El Dashboard (agregaciones)

**Archivos:** [dashboard_service.py](../backend/app/services/dashboard_service.py) → [api/dashboard.py](../backend/app/api/dashboard.py) →
[frontend/src/api/dashboard.ts](../frontend/src/api/dashboard.ts) → [pages/dashboard/](../frontend/src/pages/dashboard/).

- `get_dashboard_overview` recorre las postulaciones y calcula totales, promedios (puntaje
  ATS, interés), tiempo medio de respuesta y las mejores oportunidades. Un solo endpoint
  devuelve todo lo que la pantalla necesita.
- En el frontend, `DashboardPage` reparte esos datos a componentes pequeños: `KpiCard`,
  `StatusPieChart`, `ApplicationsPerMonthChart`, `HorizontalBarChart`, `PipelineTable`. Los
  gráficos usan **Recharts**.

**Ejercicio:** cambia el título de un `KpiCard` y mira cómo se actualiza al instante
(Vite recarga en caliente).

---

## Etapa 6 · Tareas largas en segundo plano

Generar un CV con IA tarda minutos; una petición HTTP normal no puede esperar tanto. Por eso
existe un sistema de **trabajos**.

**Archivos:** [job_runner.py](../backend/app/services/job_runner.py) y [ai/cancellation.py](../ai/cancellation.py).

- `start_job(fn, ...)` lanza la función en un **hilo** y devuelve un `job_id` al instante.
- El estado del trabajo (`running` → `succeeded` / `failed` / `cancelled`) vive en un
  diccionario en memoria. Por eso se pierde si reinicias el servidor.
- El frontend pregunta cada 2 segundos `GET .../jobs/{id}` hasta que termina (*polling*).
- **Cancelar:** un hilo de Python no se puede matar a la fuerza, así que se usa un
  `threading.Event` ("bandera de parar"). El código largo llama a `cancellation.check()` en
  puntos seguros (antes y después de cada llamada a la IA) y, si la bandera está levantada,
  lanza `Cancelled` y se detiene limpiamente.
- `time_limit`: un temporizador marca el trabajo como fallido si pasa de 8 minutos.

**Ejercicio:** lee `start_job` línea por línea y dibuja en papel qué hilos existen
(el del servidor, el del trabajo y el del temporizador).

---

## Etapa 7 · La parte de IA (`ai/`)

Este paquete **no depende de FastAPI**: son herramientas puras que los servicios usan.

| Archivo | Qué hace | Léelo para entender |
|---|---|---|
| [prompts.py](../ai/prompts.py) | Guarda los textos de instrucciones ("system prompts") que se envían a la IA, y permite sobrescribirlos desde la UI. | Cómo se le "explica" la tarea a un modelo. |
| [deepseek_client.py](../ai/deepseek_client.py) | Cliente HTTP de DeepSeek y los flujos: generar/refinar CV, puntaje ATS, clasificar correos, analizar ofertas. | Cómo se llama a un LLM, se reintenta y se repara su salida. |
| [latex_compiler.py](../ai/latex_compiler.py) | Ejecuta el programa Tectonic para convertir LaTeX en PDF. | Cómo Python lanza programas externos (`subprocess`). |
| [resume_renderer.py](../ai/resume_renderer.py) | Calcula la ruta del PDF de cada borrador generado (`storage/resumes/`). | Nombre con marca de tiempo. |
| [knowledge_base.py](../ai/knowledge_base.py) | Lee y guarda tu plantilla `.tex` y tu catálogo de habilidades `.md`. | Archivos reales con *fallback* a los ejemplos. |
| [gmail_client.py](../ai/gmail_client.py) | Lee tu correo por IMAP en modo solo lectura. | Protocolo IMAP y decodificación de correos. |

**Cómo leer `deepseek_client.py` (588 líneas):** no lo leas de arriba a abajo.
1. Mira las constantes del inicio (URL, modelo, tiempos).
2. Lee `_chat_completion`: la llamada HTTP real, con sus errores.
3. Lee `_parse_json_object` y `_strip_code_fence`: la IA a veces responde con formato
   extra y hay que limpiarlo.
4. Lee `generate_tailored_resume` y `_compile_with_fix_retries`: el ciclo *generar LaTeX →
   compilar → si falla, mandar el error a la IA para que lo corrija (hasta 2 veces)*.
5. El resto son variantes del mismo patrón.

**Idea clave:** la salida de un LLM es **no confiable**. Por eso el código siempre la valida
y recorta antes de usarla (ver `_clean_result` en `inbox_service.py` y `_int_in_range` en
`application_assistant.py`).

---

## Etapa 8 · El generador de CVs, de punta a punta

**Archivos:** [ats_service.py](../backend/app/services/ats_service.py), [api/ats.py](../backend/app/api/ats.py), y en el frontend
[pages/ats/](../frontend/src/pages/ats/).

Flujo de `generate_draft`:
1. Carga tu plantilla LaTeX y tu catálogo de habilidades (`knowledge_base`).
2. Lanza **dos procesos en paralelo** con `_run_in_parallel`: uno genera el PDF (LaTeX) y
   otro genera el CV estructurado en JSON que se guarda con el borrador.
3. Sobrescribe los datos de contacto con los del perfil guardado (no se fía de la IA para eso).
4. Guarda el borrador en la base de datos y **solo entonces** borra el anterior. Así, un
   fallo nunca te deja sin tu último CV bueno.

`refine_draft` (el chat para pedir cambios) sigue el mismo patrón.

En el frontend: `GeneratorTab.tsx` arranca el trabajo y hace el *polling*; `ChatPanel.tsx`
es el chat; `DocumentsTab.tsx` edita la plantilla y el catálogo; `PromptsTab.tsx` edita los
prompts; `useDocumentsEditor.ts` y `useSpeechToText.ts` son hooks propios.

---

## Etapa 9 · El agente de la bandeja de entrada (Inbox)

**Archivos:** [inbox_service.py](../backend/app/services/inbox_service.py), [gmail_client.py](../ai/gmail_client.py),
[pages/inbox/InboxPage.tsx](../frontend/src/pages/inbox/InboxPage.tsx).

Lee `sync_inbox` siguiendo estos pasos:
1. Descarga solo los correos que *parecen* de empleo (palabras clave o empresas que ya
   sigues) y que no hayan sido procesados antes (`message_id` único).
2. Los manda a la IA en lotes de 8 para clasificarlos.
3. `_clean_result` valida cada respuesta: categoría desconocida → `other_update`; id de
   postulación inventado → `None`.
4. Guarda cada correo como una **sugerencia** pendiente. Nada cambia en tus postulaciones
   hasta que tú aceptas (`accept_suggestion`) o descartas (`dismiss_suggestion`).

Esto muestra un buen principio de diseño: **la IA propone, el usuario decide**.

---

## Etapa 10 · Perfil y utilidades

- [profile_service.py](../backend/app/services/profile_service.py): guarda el perfil en la base de datos (lo importa una vez de `storage/profile.json`); si no hay ninguno,
  usa el ejemplo y deja una pista en el log.
- [application_assistant.py](../backend/app/services/application_assistant.py): pre-rellena el formulario de
  nueva postulación a partir de la oferta pegada y, opcionalmente, tu CV (extrae texto de
  PDF, DOCX, JSON o TXT).
- [frontend/src/utils/usePersistentState.ts](../frontend/src/utils/usePersistentState.ts): un `useState` que guarda
  su valor en `localStorage`. Es lo que permite que un trabajo siga "visible" si cambias de
  página o recargas.
- [frontend/src/theme/tokens.ts](../frontend/src/theme/tokens.ts) y `index.css`: colores y estilos globales.

---

## Etapa 11 · Los tests

**Archivos:** carpeta [tests/](../tests/).

Los tests comprueban que el código funciona sin usar internet ni servicios reales (DeepSeek,
Gmail y Tectonic están simulados).

1. Empieza por [tests/conftest.py](../tests/conftest.py): crea una base de datos temporal para cada test
   y reemplaza `get_db`. Así los tests nunca tocan tus datos.
2. Lee un test sencillo de `tests/test_api.py` (usa `TestClient` para llamar a la API como si
   fuera el navegador).
3. Lee `tests/test_services.py` para ver la lógica probada sin HTTP.

Leer tests es la mejor forma de ver **cómo se espera que se use** cada función.

Ejecútalos con `python -m pytest` desde la raíz del repositorio.

---

## Dónde está cada cosa (referencia rápida)

| Quiero entender... | Mira... |
|---|---|
| Cómo arranca el servidor | `backend/app/main.py` |
| Qué endpoints existen | `backend/app/api/*.py` o `http://localhost:8000/docs` |
| Qué formato tienen los datos | `backend/app/schemas/*.py` y `frontend/src/types/*.ts` |
| Dónde está la lógica de negocio | `backend/app/services/*.py` |
| Qué SQL se ejecuta | `Database/queries.py` |
| Cómo se elige PostgreSQL o SQLite | `Database/database.py` |
| Cómo se llama a la IA | `ai/deepseek_client.py` |
| Qué le digo a la IA | `ai/prompts.py` (y editable desde la pestaña Prompts) |
| Qué rutas/páginas hay | `frontend/src/App.tsx` |
| Cómo el frontend llama al backend | `frontend/src/api/*.ts` |
| Cómo se arranca todo en Windows | `launcher/start.ps1` |
| Dónde se guardan mis archivos | `storage/` |

## Glosario

- **Endpoint:** una dirección de la API (`GET /api/applications`).
- **Router:** agrupa los endpoints de un tema (postulaciones, inbox...).
- **Servicio:** módulo con la lógica de negocio.
- **Schema:** definición de la forma de un dato (Pydantic en Python, tipos en TypeScript).
- **Inyección de dependencias:** que una función *reciba* lo que necesita (como la base de
  datos) en lugar de crearlo ella misma.
- **Proxy:** Vite reenvía las llamadas `/api` al backend para que el navegador crea que todo
  está en el mismo sitio.
- **Polling:** preguntar cada cierto tiempo "¿ya terminó?".
- **LLM:** modelo de lenguaje (aquí, DeepSeek).
- **Prompt:** las instrucciones que se envían al modelo.
- **ATS:** sistema que usan las empresas para filtrar CVs; aquí se estima qué tan bien
  pasaría tu CV un filtro así.
- **Hilo (thread):** tarea que corre en paralelo.
- **Query / Mutation (React Query):** leer datos / cambiar datos.

## Orden sugerido si tienes poco tiempo

1. Etapa 1 (10 min) → 2 (1 h) → 3 (1 h) → **4 (30 min, el ejercicio central)**.
2. Después, según tu interés: Dashboard (5), IA (7–8) o Inbox (9).
