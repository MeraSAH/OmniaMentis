# Corporal: verificación de adultos

Corporal es solo para mayores de 18 años. No hay menores.

## Cómo funciona
1. La persona abre **Corporal** en el panel de módulos, elige su nivel y envía:
   - **Adulto:** foto de la cédula (o documento de su país) + foto del rostro.
   - **Adulto estudiante (18 a 25 años):** lo anterior + documento oficial de la universidad.
2. Tú (y solo tú, desde este ordenador) abres `fons_panel.html` y, en **verificaciones de adultos**, comparas:
   cédula ↔ rostro ↔ fecha de nacimiento declarada ↔ documento universitario. Pulsas **APROBAR** o **RECHAZAR**.
3. Si apruebas, Corporal se abre en el chat para esa cuenta.

## Qué se borra y cuándo
| Situación | Imágenes |
|---|---|
| Aprobada | se borran a las 24 h |
| Rechazada | se borran al instante |
| Nadie la revisa | a los 7 días la solicitud expira y se borran |
| La persona borra su cuenta | se borra todo (imágenes, solicitud, consentimientos) |

Se conserva solo: estado, nivel, fecha de decisión y la fecha en que vence el nivel estudiante
(al cumplir 26 años pasa solo a Adulto). La fecha de nacimiento declarada se guarda únicamente mientras la
solicitud está pendiente.

## Seguridad
- El panel y las imágenes solo se sirven a este ordenador (mismo bloqueo local que el resto del Fons).
- Cada vista de imagen, aprobación y rechazo queda en la bitácora del Fons (`data/fons_audit.jsonl`).
- Si falla el verificador, Corporal queda cerrado (nunca abierto).
- Los archivos están en `data/verification_files/` con permisos privados y **sin cifrar**; duran poco.
- Máximo 5 solicitudes por hora por cuenta y 3 rechazos en 30 días antes de esperar.

## Medida sensible (opcional)
Solo adultos verificados y con consentimiento explícito (texto versionado: la medida no afecta la sexualidad).
En el panel de Corporal: se elige **de dónde se mide** (hueso púbico, base o perímetro) y los **cm**. Se guarda como
registro `medida_intima` del módulo, con historial y gráfica. No se compara ni se califica. Rangos aceptados:
longitud 3–30 cm, perímetro 5–25 cm. Retirar el consentimiento detiene el uso; los registros siguen en el módulo y
se pueden borrar con «Borrar los datos de este módulo».

## Fotos de progreso (opcional)
Consentimiento propio (texto versión 2026-11-29). Cifradas; las ve su dueña/o y, para moderar, el administrador (ver «Moderación de fotos»).
JPG o PNG, hasta 5 MB y 24 por cuenta. Se les quitan los metadatos (EXIF/GPS, comentarios, texto). Se borran una a una
o con la cuenta. Carpeta: `data/progress_photos/` (permisos privados, sin cifrar; ya está en `.gitignore`).

## Comando «/» (solo desarrollador)
Permite entregar un mensaje a un módulo concreto sin pasar por la puntuación de palabras clave.
- Habilitación: variable `OMNIA_DEV_EMAILS` (correos separados por coma). Vacía = nadie puede usarlo.
- Al escribir `/` en el chat aparece el selector de módulos. También: `/` solo muestra la ayuda.
- Formato: `/[Nombre del módulo] mensaje`. Ejemplos:
  - `/[Corporal Verified] hueso púbico 15.2`
  - `/[Corporal Verified] base 14.5`
  - `/[Corporal Verified] perímetro 12`
  - `/[NutriVida] soy hombre, peso 70 kg, mido 175 cm, cuello 38, cintura 85, brazo 32, pantorrilla 36`
- Sigue pasando por la ética y por los mismos controles de edad y de verificación: el comando NO salta Corporal.
- Estos mensajes no se guardan en el historial de la conversación, ni en el eco, ni en el registro de investigación.

## Pendiente
Revisión legal por un abogado (a cargo del dueño). (Hecho) Cifrado en reposo: ver sección «Cifrado de imágenes».


## Cifrado de imágenes (en reposo)

Las fotos de verificación y las fotos de progreso se guardan cifradas con AES-256-GCM
(un archivo = un cifrado; cabecera `OMB1` + id de clave + nonce; el nombre del archivo va
autenticado, así que un archivo renombrado o alterado no se abre).

**Configuración**
1. `pip install cryptography`
2. `python scripts/generar_clave_imagenes.py` y pegar la línea `OMNIA_IMAGE_KEY=...` en `.env`.
3. **Guarda una copia de la clave fuera de este equipo.** Sin ella las imágenes no se pueden recuperar.
4. Sin clave, la verificación Corporal queda cerrada (503) — nunca se guarda en claro.

**Rotación**: genera una clave nueva, ponla en `OMNIA_IMAGE_KEY` y mueve la anterior a
`OMNIA_IMAGE_KEY_OLD` (varias separadas por coma). Las imágenes antiguas se siguen leyendo.
Los archivos que hubieran quedado sin cifrar se cifran solos al arrancar.

**Respaldos**: excluye `.env` del mismo respaldo que `data/`; si van juntos, el cifrado no protege nada.

## Moderación de fotos de progreso (administrador)
Desde el panel Fons (`fons_panel.html`, solo este equipo) → **fotos de progreso (moderación)**:
- Ves cada foto **sin saber de quién es**. Opciones: **CONSERVAR** (queda marcada como revisada) o **DESCARTAR** con un motivo
  de lista cerrada (`no_corresponde`, `ilegible`, `inadecuada`, `otra`). Al descartar, la foto se borra del disco y la persona ve
  un aviso con el motivo (nunca quién la revisó) que puede cerrar con «Entendido».
- Solo se ven fotos de cuentas **verificadas** y con el consentimiento **vigente** (versión 2026-11-29). Si la persona retira el
  consentimiento o su verificación vence, la foto desaparece de tu cola. Los consentimientos anteriores (2026-11-16) dejan de valer:
  cada persona debe aceptar de nuevo el texto que declara la revisión.
- Cada vista, conservación y descarte queda en `data/fons_audit.jsonl` (`photo_view`, `photo_reviewed`, `photo_discarded`).
- La persona puede borrar sus fotos cuando quiera; todo se borra al eliminar la cuenta (fotos y avisos).
- Antes de abrirlo a usuarios reales conviene que el abogado revise el texto de consentimiento y el Anexo A de `legal/privacidad.html`.

## Diseño futuro: base de datos
El acceso a las imágenes pasa por la interfaz `BlobStore` (`put/get/delete/exists/names`) en `src/core/storage/blob_store.py`,
de modo que se puede sustituir por una base de datos o almacenamiento remoto sin tocar el resto (las reglas de quién ve qué
están en `VerificationStore` y `main_flask.py`, no en el almacenamiento).
