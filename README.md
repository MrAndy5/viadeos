# TikTok Content Posting API (Borradores / Inbox)

Integración en Python para autenticar tu cuenta de TikTok vía OAuth 2.0 (`video.upload`) y subir videos `.mp4` directamente a tu bandeja de borradores (Inbox) en la app de TikTok.

## 1. Crear la app en TikTok for Developers

1. Entra a [TikTok for Developers](https://developers.tiktok.com/) e inicia sesión.
2. Ve a **Manage apps** -> **Connect an app** (o **Create app**).
3. En la configuración de la app, añade estos dos productos:
   - **Login Kit**: configura el **Redirect URI** exactamente como `http://localhost:8080/callback`.
   - **Content Posting API**: habilita el permiso/scope **`video.upload`** (para subir a borradores; no requiere auditoría pública para uso en modo Sandbox / borradores propios).
4. Si tu app está en modo **Sandbox**, ve a **Sandbox settings** y añade tu cuenta de TikTok como **Target User** para poder autorizarla durante las pruebas.
5. Copia tu **Client Key** y **Client Secret**.

## 2. Instalar dependencias y configurar `.env`

```powershell
py -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edita `.env` y pega tu `TIKTOK_CLIENT_KEY` y `TIKTOK_CLIENT_SECRET`.

## 3. Autorizar tu cuenta (OAuth)

```powershell
py tiktok_auth.py
```

Se abrirá tu navegador para iniciar sesión en TikTok y autorizar `video.upload`. Al aceptar, los tokens se guardarán en `tokens.json` (y `tiktok_upload.py` refrescará el `access_token` automáticamente cuando caduque).

## 4. Subir un video a borradores

```powershell
py tiktok_upload.py ruta\a\tu_video.mp4
```

Cuando termine, recibirás una notificación en tu app móvil de TikTok para revisar el borrador, añadir descripción/sonido si quieres y publicarlo.
