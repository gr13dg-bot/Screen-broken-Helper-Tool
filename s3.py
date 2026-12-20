import http.server as h
import subprocess as s
import traceback as tr
import urllib.parse as u


class H(h.BaseHTTPRequestHandler):
    def do_GET(self):
        q = u.parse_qs(u.urlparse(self.path).query)
        c = q.get("c", [""]).pop()

        self.send_response(200)
        self.send_header("Content-Type", "text/html;charset=utf-8")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()

        def send(x):
            raw = x.encode("utf-8", "replace")
            self.wfile.write(f"{len(raw):x}\r\n".encode() + raw + b"\r\n")
            self.wfile.flush()

        send(
            '<form action="/" method="get">'
            '<input name="c" autofocus style="width:75%">'
            "<button>Run</button>"
            "</form><pre>"
        )

        if not c:
            send("s3 ready</pre>")
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
            return

        if c.startswith("python ") and " -u" not in c:
            c = "python -u" + c[6:]
        if c.startswith("py ") and " -u" not in c:
            c = "py -u" + c[2:]

        try:
            p = s.Popen(
                c,
                text=True,
                shell=True,
                encoding="cp874",
                errors="replace",
                stdout=s.PIPE,
                stderr=s.STDOUT,
            )
            for line in p.stdout:
                send(line)
            p.wait()
            send(f"\n[EXIT {p.returncode}]\n</pre>")
        except Exception:
            send(tr.format_exc() + "</pre>")

        self.wfile.write(b"0\r\n\r\n")
        self.wfile.flush()

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    h.ThreadingHTTPServer(("", 8003), H).serve_forever()
