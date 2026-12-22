# Publicar Sobremesa en internet

La aplicación corre en **Render** y la base de datos en **Neon**. Al terminar tendrás un enlace
como `https://sobremesa.onrender.com` para mandar a clientes. Precios y límites consultados el
21 de diciembre de 2026; confirma en las páginas enlazadas al final.

## Por qué estos dos

- **Render** ya lo usas con la API de Coffee Manager, da HTTPS y publica solo con cada `git push`.
- **La base no va en Render** porque su PostgreSQL gratis caduca a los 30 días y luego se borra.
- **Neon** no caduca ni pide tarjeta: da 1 GB y 100 horas de cómputo al mes. Se duerme sola a los
  5 minutos y despierta en menos de un segundo. Supabase también serviría, pero según tu guía de
  Coffee Manager se pausa tras 7 días sin uso y hay que reactivarla a mano, mala idea para un portafolio.

## 1. Sube el código a GitHub

Crea en GitHub un repositorio vacío llamado `sobremesa` (puede ser privado) y, en la carpeta del
proyecto:

```
git remote add origin https://github.com/FrancoPablo778/sobremesa.git
git push -u origin main
```

## 2. Crea la base en Neon

1. Entra a <https://neon.com> con tu cuenta de GitHub y crea un proyecto `sobremesa`.
2. Región: **AWS US West 2 (Oregon)**, la misma zona que usaremos en Render.
3. Pulsa **Connect**, **apaga** *Connection pooling* y copia la cadena, que empieza con
   `postgresql://`. Se pega tal cual; la aplicación la adapta.

Esa cadena contiene la contraseña de la base. No la mandes por chat ni la subas a Git.

## 3. Publica en Render

1. En <https://dashboard.render.com>: **New > Blueprint** y pulsa **Connect** junto al repositorio `sobremesa`.
2. Render lee `render.yaml` y te pide un solo valor, `DATABASE_URL`: pega la cadena de Neon, sin
   comillas. La `SECRET_KEY` la genera Render.
3. Pulsa **Deploy Blueprint** y espera a que diga **Live**. Las tablas y los datos ficticios se crean solos.
4. Abre la dirección `https://….onrender.com` que aparece arriba. Si el nombre `sobremesa` ya estaba
   ocupado, Render le agrega unas letras.

**Si te pide una tarjeta o prefieres hacerlo a mano**, como en Coffee Manager: **New > Web Service**, lenguaje Python,
plan Free, y copia de `render.yaml` el *build command*, el *start command*, el *health check path* y
las variables (la columna KEY es el nombre y VALUE el valor). Para `SECRET_KEY` usa
`uv run python -c "import secrets; print(secrets.token_hex(32))"`.

## 4. Crea tu cuenta de administrador

Desde tu computadora, en la carpeta del proyecto. Las variables solo viven en esa ventana:

```
$env:DATABASE_URL="la cadena de Neon"
$env:SECRET_KEY="cualquier-texto"
uv run flask create-admin
```

La cuenta de demostración no puede cambiar roles ni contraseñas; la tuya sí.

## 5. Comprueba antes de mandar el enlace

- [ ] En una ventana de incógnito, los dos botones de demostración entran.
- [ ] Como cliente no aparece **Mesas**, y `/mesas/` responde "No tienes permiso".
- [ ] Desde el celular se ve bien.
- [ ] Tu cuenta entra y la contraseña equivocada no.

## Mandarlo a clientes

El plan gratis de Render se duerme tras 15 minutos sin visitas y la siguiente tarda cerca de un
minuto en abrir. Tienes dos opciones:

- **Gratis:** abre el enlace tú un par de minutos antes de mandarlo o de la reunión.
- **7 USD al mes:** cambia el servicio al plan de pago más barato y no se duerme. Conviene cuando
  estés buscando clientes en serio, porque muchos no esperan un minuto.

Mensaje que puedes usar:

> Hola, te comparto un sistema de reservaciones para cafeterías que desarrollé:
> https://….onrender.com
> Entra con un clic como cliente para apartar una mesa, y como administrador para ver la agenda.
> No hay que registrarse y los datos son de ejemplo, así que puedes mover lo que quieras. Si tarda
> en abrir la primera vez, dale un minuto.

## Si una cafetería lo va a usar de verdad

Publica **otra copia con su propia base** y `DEMO_MODE` en `0`. Con la demostración encendida
cualquiera puede entrar como administrador, y el registro de clientes está cerrado. Además usa planes de pago y haz respaldos con `pg_dump`.

## Si algo falla

| Lo que ves | Qué revisar |
|---|---|
| `Falta la variable de entorno …` en los *Logs* | Esa variable no está en **Environment** |
| `password authentication failed` | La cadena no se copió completa; cópiala otra vez de Neon |
| "Algo falló en el servidor" | El detalle está en **Logs** de Render |
| Entras y te regresa a la página de entrada en tu computadora | Pon `APP_ENV=development` en `.env` |

Para volver a una versión anterior: en Render, **Events > Rollback**. No deshace cambios en la base.

## Fuentes

- [Límites del plan gratis de Render](https://render.com/docs/free)
- [Precios de Render](https://render.com/pricing)
- [Precios y límites de Neon](https://neon.com/pricing)
