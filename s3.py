import http.server as h
import pathlib as P
import re
import subprocess as s
import traceback as tr
import urllib.parse as u

CHUNK_SIZE = 1024 * 256  # 256 KB ต่อรอบ


def safe_subpath(raw_dir: str) -> P.Path:
    base = P.Path.cwd().resolve()
    if not raw_dir:
        return base
    clean = raw_dir.replace("\\", "/").strip("/")
    target = (base / clean).resolve()
    if target == base or base in target.parents:
        return target
    return base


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
            "</form>"
            '<form action="/up" method="post" enctype="multipart/form-data" style="margin-top:8px">'
            '<input type="file" name="f" multiple>'
            '<input name="d" placeholder="subdir (optional)">'
            "<button>Upload</button>"
            "</form><pre>"
        )

        if not c:
            send("s3+up ready (port 8003)</pre>")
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

    def do_POST(self):
        parsed = u.urlparse(self.path)
        if parsed.path != "/up":
            self.send_response(404)
            self.end_headers()
            return

        q = u.parse_qs(parsed.query)
        subdir = q.get("d", [""]).pop()

        ct = self.headers.get("Content-Type", "")
        cl = int(self.headers.get("Content-Length", "0") or "0")

        # โหมดรับไฟล์ดิบแบบสตรีม (เหมาะกับ curl -T / PUT)
        if "multipart/form-data" not in ct:
            fn = P.Path(q.get("name", ["upload.bin"]).pop()).name or "upload.bin"
            out_dir = safe_subpath(subdir)
            out_dir.mkdir(parents=True, exist_ok=True)
            out_path = out_dir / fn
            written = self._stream_to_file(out_path, cl if cl > 0 else None)
            self._reply_text(200, f"OK: {out_path} ({written} bytes)\n")
            return

        m = re.search(r"boundary=([^;]+)", ct)
        if not m or cl <= 0:
            self._reply_text(400, "Bad multipart request\n")
            return

        boundary = m.group(1).strip().strip('"').encode()
        delim = b"--" + boundary
        saved = []

        # สตรีมอ่าน body แบบจำกัดบัฟเฟอร์ผ่านไฟล์ชั่วคราวข้าง ๆ โฟลเดอร์ปลายทาง
        tmp_path = P.Path.cwd() / f".tmp_up_{id(self)}.bin"
        try:
            self._stream_to_file(tmp_path, cl)
            data = tmp_path.read_bytes()
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

        # ดึงค่า subdir จากฟิลด์ฟอร์มถ้ามี
        form_dir = subdir
        for part in data.split(delim)[1:]:
            if b"\r\n\r\n" not in part:
                continue
            hdr, body = part.split(b"\r\n\r\n", 1)
            body = body[:-2] if body.endswith(b"\r\n") else body
            if body.endswith(b"--"):
                body = body[:-2]
            if b'name="d"' in hdr and b"filename=" not in hdr:
                form_dir = body.decode("utf-8", "replace").strip()

        out_dir = safe_subpath(form_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        for part in data.split(delim)[1:]:
            if b"filename=" not in part or b"\r\n\r\n" not in part:
                continue
            hdr, body = part.split(b"\r\n\r\n", 1)
            if body.endswith(b"--\r\n"):
                body = body[:-4]
            elif body.endswith(b"\r\n"):
                body = body[:-2]
            elif body.endswith(b"--"):
                body = body[:-2]

            fn_m = re.search(rb'filename="([^"]*)"', hdr)
            if not fn_m:
                continue
            raw_name = fn_m.group(1).decode("utf-8", "replace")
            name = P.Path(raw_name.replace("\\", "/")).name
            if not name:
                continue
            out_path = out_dir / name
            out_path.write_bytes(body)
            saved.append(f"{out_path} ({len(body)} bytes)")

        if not saved:
            self._reply_text(400, "No file found\n")
            return
        self._reply_text(200, "OK:\n" + "\n".join(saved) + "\n")

    def _stream_to_file(self, out_path: P.Path, total: int | None) -> int:
        remaining = total
        written = 0
        with out_path.open("wb") as fp:
            while True:
                to_read = CHUNK_SIZE if remaining is None else min(CHUNK_SIZE, remaining)
                if to_read <= 0:
                    break
                buf = self.rfile.read(to_read)
                if not buf:
                    break
                fp.write(buf)
                written += len(buf)
                if remaining is not None:
                    remaining -= len(buf)
        return written

    def _reply_text(self, code: int, text: str):
        raw = text.encode("utf-8", "replace")
        self.send_response(code)
        self.send_header("Content-Type", "text/plain;charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    h.ThreadingHTTPServer(("", 8003), H).serve_forever()
