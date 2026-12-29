# Sobremesa

Reservaciones de mesas para cafeterías, con cuentas y roles, hecho con **Flask** y **PostgreSQL**.
La clientela elige su mesa en el local en 3D y la cafetería ve su día en una agenda. La página de
entrada tiene una demostración de un clic, con datos ficticios, para enseñarla a clientes.

Para publicarla en internet sigue [`docs/publicar.md`](docs/publicar.md).

## Qué puede hacer cada rol

| | Cliente | Administrador |
|---|---|---|
| Crear, ver, cambiar y cancelar sus reservaciones | Sí | Sí |
| Ver la agenda y gestionar las reservaciones de todos | No | Sí |
| Marcar que alguien ya llegó | No | Sí |
| Crear, editar, quitar, recuperar y acomodar mesas | No | Sí |
| Cambiar roles y contraseñas, desactivar cuentas | No | Sí |

El servidor comprueba el permiso en cada ruta. Si un cliente escribe la dirección de una
reservación ajena recibe "no existe".

## Correrlo en tu computadora (PowerShell)

Necesitas [uv](https://docs.astral.sh/uv/) y una base PostgreSQL. La más cómoda es una gratis en
Neon, aparte de la que uses para publicar.

```
uv sync
copy .env.example .env          # y llena DATABASE_URL y SECRET_KEY
uv run flask db upgrade         # crea las tablas
uv run flask seed-demo          # datos ficticios, si DEMO_MODE=1
uv run flask create-admin       # tu cuenta de administrador
uv run flask run --debug        # http://localhost:5000
```

Con `DEMO_MODE=1` el registro está cerrado. Para probar **Crear cuenta**, ponlo en `0`.

Pruebas, con una base **desechable** (borran su contenido):

```
$env:TEST_DATABASE_URL="postgresql://..."
uv run pytest
```

## Cómo está organizado

| Archivo | Responsabilidad |
|---|---|
| `app/auth.py` | Crear cuenta, entrar, salir, cambiar contraseña |
| `app/passwords.py` | Hash y comprobación de contraseñas |
| `app/sessions.py` | Sesiones y permisos |
| `app/throttle.py` | Espera creciente tras intentos fallidos |
| `app/reservations.py` | Reservar, cambiar, cancelar y agenda |
| `app/tables.py`, `app/people.py` | Mesas y cuentas |
| `app/schedule.py` | Horario de la cafetería |
| `app/floor.py` | Medidas del local y lugar de cada mesa |
| `app/static/cafeteria/` | Vista 3D: modelo, escena y las dos páginas que la usan |
| `modelo3d/modelo.py` | Genera el modelo en Blender con las piezas de Aforo |
| `app/demo.py` | Demostración |
| `app/models.py`, `migrations/` | Tablas y cambios al esquema |

Para adaptarlo a una cafetería, cambia el horario, la duración y los días de anticipación al
principio de `app/schedule.py`.

## Cómo funciona el login

Está escrito desde cero, sin una biblioteca de autenticación, para poder explicarlo completo.

1. **Contraseña.** Se guarda un hash **scrypt** con sal, nunca la contraseña. Cada intento ocupa unos
   32 MB de memoria, lo que encarece adivinar en masa. Si el correo no existe se calcula un hash
   igual, para que el tiempo de respuesta no lo delate.
2. **Sesión.** Al entrar se crea un código al azar. El navegador lo recibe en una cookie `HttpOnly`,
   que JavaScript no puede leer, y la base guarda solo su hash. Quien robe la base no obtiene
   sesiones utilizables.
3. **Dispositivos.** Como cada sesión es una fila, se puede ver dónde está abierta y cerrarla de
   verdad. Cambiar la contraseña cierra las demás.
4. **Intentos fallidos.** Desde el quinto fallo hay que esperar 30 segundos, luego 1 minuto, 2, 4,
   hasta 15.
5. **CSRF.** Cada formulario lleva un token, porque el navegador manda la cookie solo y otro sitio
   podría aprovecharlo.

## Dos reservaciones a la vez

Revisar si la mesa está libre y después guardar no basta: dos personas pueden revisar en el mismo
instante. Por eso la regla vive en PostgreSQL, como una **restricción de exclusión**: la misma mesa
no admite dos periodos que se encimen, salvo que una esté cancelada. Una prueba manda ocho
reservaciones simultáneas y comprueba que gana una sola.

## La cafetería en 3D

El modelo (`local.glb`, 1.1 MB) trae el local vacío y una mesa de cada tamaño, de 1 a 12 lugares. Dónde
va cada una está en PostgreSQL (`x`, `y` y si está girada), así que el administrador las mueve en
**Mesas > Acomodar en 3D** sin tocar Blender.

- **La lista de mesas sigue ahí.** El formulario funciona sin JavaScript y sin 3D; la vista solo marca
  la opción que se toca. Quien use teclado o lector de pantalla tiene lo mismo.
- **Cambiar la hora no recarga el local.** Se pide la misma página y se cambian las partes necesarias.
- **Solo se dibuja cuando algo cambia**, para no gastar batería.
- **Sin nombres.** La página recibe si una mesa está ocupada, nunca por quién.
- [Three.js](https://threejs.org) 0.180 va copiado en `app/static/vendor/` porque la política de
  seguridad del sitio no permite código de otros dominios. Su único cambio es la ruta de los `import`.

## Límites conocidos

- El local en 3D es uno solo: para otro con otra forma hay que generar otro modelo.

- No se verifica el correo ni hay recuperación de contraseña; la cambia un administrador.
- Crear cuenta avisa si un correo ya está registrado.
- La espera es por correo: alguien podría provocarla a propósito en la cuenta de otra persona.
- El horario es igual todos los días.
- En la demostración cualquiera puede escribir textos. Los ejemplos se renuevan solos con la primera
  visita del día, y también con el botón **Restablecer datos**.

Las tipografías Paytone One y Hanken Grotesk tienen licencia SIL OFL (`app/static/fonts/`).
