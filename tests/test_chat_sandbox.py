"""Claude.ai chat sandbox: only some websites are reachable. Offline tests: a local proxy that refuses every
CONNECT (like a sandbox allowlist) must give a clear, honest message, never an empty "nothing found"."""
import json, os, socketserver, subprocess, sys, tempfile, threading, unittest, zipfile

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
RUN = os.path.join(ROOT, "skills", "intentscout", "scripts", "run_search.py")

class Refuse(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.recv(4096)
        self.request.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")

class ChatSandbox(unittest.TestCase):
    def test_blocked_network_is_reported_plainly(self):
        srv = socketserver.TCPServer(("127.0.0.1", 0), Refuse)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            px = f"http://127.0.0.1:{srv.server_address[1]}"
            env = dict(os.environ, HTTPS_PROXY=px, https_proxy=px, INTENTSCOUT_HOME=tempfile.mkdtemp())
            p = subprocess.run([sys.executable, "-I", RUN, "--preset", "jobs", "--query", "python developer remote"],
                               capture_output=True, text=True, env=env, timeout=170)
        finally:
            srv.shutdown(); srv.server_close()
        out = json.loads(p.stdout)
        self.assertTrue(out["network_blocked"])
        self.assertEqual(out["candidates"], [])
        self.assertIn("nothing was searched", out["note"])
        self.assertIn("hn.algolia.com", out["note"])

    def test_zip_has_one_folder_and_no_claude_code_only_line(self):
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import build_skill_zip
        path = os.path.join(tempfile.mkdtemp(), "s.zip")
        build_skill_zip.build(path)
        z = zipfile.ZipFile(path)
        names = z.namelist()
        self.assertIn("intentscout/SKILL.md", names)
        self.assertTrue(all(n.startswith("intentscout/") for n in names))
        self.assertFalse(any("__pycache__" in n for n in names))
        md = z.read("intentscout/SKILL.md").decode()
        self.assertNotIn("allowed-tools", md)
        self.assertTrue(md.startswith("---\nname: intentscout\n"))

if __name__ == "__main__": unittest.main()
