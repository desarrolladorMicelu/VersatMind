# Proyectos compartidos

Los proyectos agrupan conversaciones y fuentes dentro de una tienda. Cada
miembro conserva su rol de tienda y, además, tiene un rol dentro del proyecto.
Los proyectos se crean y administran desde el chat; la única persona que puede
cambiar instrucciones, miembros, fuentes o archivar es el propietario.

## Modelo de datos

| Tabla | Propósito |
| --- | --- |
| `projects` | Proyecto de una tienda: nombre, descripción, instrucciones, estado y autor. |
| `project_members` | Relación única `(project_id, portal_user_id)` con rol `owner`, `editor` o `viewer`. |
| `project_sources` | Fuentes de datos (`data_sources`) habilitadas en el proyecto. |
| `chat_conversations.project_id` | Una conversación pertenece a un proyecto o es personal. |
| `conversation_history.author_portal_user_id/author_name` | Autor visible de cada mensaje de usuario. |
| `audit_log.project_id` | Vincula los eventos de auditoría al proyecto. |

La migración es `alembic/versions/0029_projects.py`. No elimina chats al
archivar: `projects.status = 'archived'` los oculta y bloquea el acceso.

## Roles del proyecto

| Rol | Leer chats | Escribir en el chat | Administrar proyecto |
| --- | --- | --- | --- |
| `owner` | Sí | Sí | Sí |
| `editor` | Sí | Sí | No |
| `viewer` | Sí | No | No |

Un proyecto siempre conserva al menos un propietario. Solo se pueden agregar
usuarios de portal con pertenencia activa a la tienda. Los usuarios de portal
sin tienda no aparecen como candidatos.

## API

Todas las rutas requieren `tenant_id` y una sesión de usuario de portal con
pertenencia activa a la tienda.

| Método | Ruta | Acceso |
| --- | --- | --- |
| `GET` | `/api/admin/projects` | Miembro. Devuelve solo sus proyectos activos. |
| `POST` | `/api/admin/projects` | Miembro de la tienda; crea el proyecto y lo hace propietario. |
| `GET` | `/api/admin/projects/{id}` | Miembro. |
| `PATCH` | `/api/admin/projects/{id}` | Propietario. Nombre, descripción e instrucciones. |
| `POST` | `/api/admin/projects/{id}/archive` | Propietario. |
| `GET` | `/api/admin/projects/{id}/available-members` | Propietario. |
| `POST` | `/api/admin/projects/{id}/members` | Propietario. |
| `PATCH` | `/api/admin/projects/{id}/members/{portal_user_id}` | Propietario. |
| `DELETE` | `/api/admin/projects/{id}/members/{portal_user_id}` | Propietario. |
| `GET` | `/api/admin/projects/{id}/available-sources` | Propietario. |
| `POST` | `/api/admin/projects/{id}/sources` | Propietario. |
| `DELETE` | `/api/admin/projects/{id}/sources/{data_source_id}` | Propietario. |

Las rutas de chat respetan la pertenencia y el rol:

- `GET /api/admin/chat/conversations` incluye conversaciones personales y las
  de proyectos donde el usuario es miembro.
- `POST /api/admin/chat/conversations` acepta `project_id`; un `viewer` recibe
  `403`.
- Renombrar o eliminar un chat de proyecto requiere ser `owner`. Los chats
  personales siguen siendo privados del creador.
- `POST /api/admin/chat/stream` bloquea a `viewer`, inyecta las instrucciones
  del proyecto y aplica la política efectiva de fuentes.

## Política efectiva: proyecto ∩ rol

`mind/projects/service.py` calcula una `SourcePolicy` restrictiva:

1. Si el proyecto no tiene fuentes, la política queda vacía. No se exponen
   herramientas de datos externos.
2. Si el rol no tiene restricciones de fuentes, el techo es exactamente el del
   proyecto.
3. Si el rol está restringido, se intersectan las claves:
   - `external_db` o `db:<alias>` del proyecto se reducen a las tablas que
     permite el rol.
   - Una tabla concreta se conserva si el rol permite la tabla o el grupo
     completo.
   - Las fuentes que el rol no permite nunca se agregan.

La política se usa para filtrar herramientas antes del LLM, validar cada
llamada y construir los fragmentos de esquema del prompt. No es solo una
restricción de interfaz.

## Instrucciones

Las instrucciones del proyecto se agregan al prompt después de las
instrucciones de la tienda y antes del catálogo de herramientas. Se aplican a
todas las conversaciones del proyecto. Si el proyecto se archiva, deja de
inyectarse porque el proyecto ya no es accesible.

## Informes

Los informes generados dentro de un chat de proyecto se comparten con los
miembros del proyecto. La descarga y vista previa validan que el solicitante
sea miembro del proyecto de la conversación, además de la tienda. El creador
del informe sigue guardado en `reports.owner` para trazabilidad.

## Auditoría

Se registran en `audit_log` con `project_id`:

- `project_created`
- `project_updated` (solo campos modificados)
- `project_archived`
- `project_member_added`
- `project_member_updated`
- `project_member_removed`
- `project_source_added`
- `project_source_removed`

No se guarda el contenido completo de las instrucciones en la auditoría; solo
los campos modificados. Las conversaciones y herramientas siguen usando los
eventos de auditoría existentes.

## Interfaz

En el chat, la sección **Proyectos** de la barra lateral lista los proyectos
del usuario. Al abrir un proyecto:

- el botón de nueva conversación crea un chat dentro del proyecto;
- el encabezado muestra el proyecto y el rol;
- la barra del proyecto abre instrucciones, miembros, fuentes y archivado;
- los mensajes muestran el autor;
- un `viewer` ve el historial con el compositor deshabilitado.

El propietario puede crear el proyecto, escribir instrucciones, agregar
miembros, elegir fuentes y archivar. Estas acciones son visibles en
**Auditoría** con etiquetas legibles.
