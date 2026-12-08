# Renovar el permiso de YouTube

1. Abrí este link y elegí la cuenta del canal: [AUTORIZAR](https://accounts.google.com/o/oauth2/v2/auth?client_id=238379505666-a4r29cgtfmk74m73vgcibopkhkmmgkmp.apps.googleusercontent.com&redirect_uri=http%3A%2F%2F127.0.0.1%3A8765&response_type=code&access_type=offline&prompt=consent&include_granted_scopes=true&scope=https%3A%2F%2Fwww.googleapis.com%2Fauth%2Fyoutube.upload+https%3A%2F%2Fwww.googleapis.com%2Fauth%2Fyoutube.readonly+https%3A%2F%2Fwww.googleapis.com%2Fauth%2Fyoutube.force-ssl+https%3A%2F%2Fwww.googleapis.com%2Fauth%2Fyt-analytics.readonly)
2. Si aparece "Google no verificó esta app": Avanzado → Ir a… (es tu propia app). Marcá todos los permisos y Continuar.
3. Te va a llevar a una página que da error (127.0.0.1). Es normal: copiá la dirección ENTERA de arriba.
4. En GitHub → Actions → el flujo principal → Run workflow: tarea `autorizar-youtube-codigo` y pegá la dirección en el campo de texto.

El link vence en unos minutos después de aceptar: hacé el paso 4 enseguida.

Generado: 2026-12-08T08:04:06-03:00
