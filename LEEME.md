# Roasted by Liberty · fábrica de reels para público de EE.UU.

Copia adaptada de Vara Libertaria: el mismo sistema (radar de noticias, guion irónico con datos verificados, voz, animación,
publicación, medición y aprendizaje), pero en **inglés** y sobre política de Estados Unidos (Trump vs. demócratas).
Vara Libertaria sigue en su propio repositorio, sin cambios.

## ⚠️ Lo que te puede costar plata o resultados

1. **Usá una clave de Gemini distinta a la de Vara Libertaria** (otro proyecto en aistudio.google.com, sin tarjeta). Si las dos páginas
   comparten la clave, comparten el cupo gratis y Vara Libertaria se puede quedar sin guiones.
2. **No mientas sobre dónde está la página.** Meta muestra en "Transparencia de la página" desde qué país se administra. El sistema
   nunca dice ser estadounidense ni votante (regla fija en los guiones y las respuestas). Nunca uses VPN ni cuentas falsas.
3. **No promociones (pagues) estos reels.** Los anuncios políticos en EE.UU. exigen autorización de Meta con identidad de allá.
4. **Es una página nueva:** para monetizar tiene que llegar de nuevo a los mínimos de Meta (seguidores y minutos vistos).
5. **Arranca en pausa y con aprobación manual** (`"pausado": true`, `"modo": "aprobar"`): nada se publica sin tu OK.

## Qué cambia respecto de Vara Libertaria

- Noticias: Google Noticias EE.UU. + Fox News, New York Post, Politico, The Hill, NPR, NYT, Washington Examiner y Breitbart.
  Medios "opositores" (para el ángulo de contradicción): CNN, MSNBC, NYT, Washington Post, NPR, etc.
- Datos oficiales: inflación (CPI), nafta y desempleo del BLS, comparando la tendencia con Biden y con Trump.
- Fotos: no hacen falta fotos tuyas. Usa fotos libres de Wikimedia Commons (las oficiales del gobierno de EE.UU. son de dominio público)
  y elige siempre la de mejor calidad.
- Horarios pensados para la costa Este (8:00, 12:30, 18:00, 20:30 y 21:30 de allá).
- Los avisos de GitHub y el panel siguen en castellano, para vos.

## Para ponerla en marcha

1. Creá la página de Facebook "Roasted by Liberty" y un Instagram profesional conectado a ella.
2. Creá una app de Meta nueva y un token (igual que para Vara Libertaria) y completá `meta` en `config.json`.
3. En el repositorio: Settings → Secrets → `GEMINI_API_KEY` (clave nueva), `META_APP_SECRET`, `META_USER_TOKEN`.
4. Corré `diagnostico`, después `muestra`. Cuando te guste, poné `"pausado": false`.
