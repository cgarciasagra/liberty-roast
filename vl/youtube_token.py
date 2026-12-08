# -*- coding: utf-8 -*-
"""
Saca el YT_REFRESH_TOKEN una sola vez, EN TU COMPUTADORA (no en GitHub).
Uso:  python -m vl.youtube_token TU_CLIENT_ID TU_CLIENT_SECRET
Se abre el navegador, elegís el canal de Vara Libertaria y aceptás. Al final te muestra el token para pegar en GitHub.
"""
import sys, http.server, urllib.parse, webbrowser, requests

PUERTO = 8765


def main():
    cid, sec = sys.argv[1], sys.argv[2]
    redir = "http://127.0.0.1:%d" % PUERTO
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": redir, "response_type": "code", "access_type": "offline", "prompt": "consent",
        # force-ssl: subir, miniaturas, comentarios y listas · yt-analytics: CTR de las miniaturas (para aprender cuál se cliquea)
        "scope": "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly "
                 "https://www.googleapis.com/auth/youtube.force-ssl https://www.googleapis.com/auth/yt-analytics.readonly"})
    codigo = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            codigo["c"] = (q.get("code") or [""])[0]
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers()
            self.wfile.write("<h2>Listo. Volvé a la ventana negra.</h2>".encode())

        def log_message(self, *a):
            pass

    print("Abriendo el navegador… si no se abre, copiá este link:\n" + url)
    webbrowser.open(url)
    http.server.HTTPServer(("127.0.0.1", PUERTO), H).handle_request()
    r = requests.post("https://oauth2.googleapis.com/token", data={"code": codigo["c"], "client_id": cid, "client_secret": sec,
                      "redirect_uri": redir, "grant_type": "authorization_code"}, timeout=60).json()
    if "refresh_token" not in r:
        print("No vino el token:", r); return
    print("\nPegá esto en GitHub como secret YT_REFRESH_TOKEN:\n\n" + r["refresh_token"] + "\n")


if __name__ == "__main__":
    main()
