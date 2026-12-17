"""Disposable, offline Docker Compose trial with no host ports or bind mounts."""
import json
import os
import signal
import tempfile
from pathlib import Path
import release as r


class Sandbox(r.Docker):
    def __init__(self, path):
        super().__init__(path)
        self.name = path.name
        self.failures = 0

    def current(self):
        return self.docker("inspect", "-f", "{{.Image}}", self.name)

    def prepare(self):
        pass

    def idle(self):
        return True

    def check(self, version):
        answer = self.docker("exec", self.name, "node", "-e",
            "fetch('http://127.0.0.1:8089/').then(r=>console.log(r.status))")
        if answer == "503":
            self.failures += 1
        r.require(answer == "200", "Hibás tesztválasz")


def trial():
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="stremio-trial-") as work:
        path = Path(work)
        box = Sandbox(path)
        old = r.NAME + ":resume-0.8.8"
        old_id = box.image(old)
        images = box.docker("image", "ls", "--format", "{{.Repository}}:{{.Tag}}").splitlines()
        bad = next(t for t in images if r.TAG.fullmatch(t) and t.startswith(r.NAME+":")
                   and "0.8.7" in t and box.image(t) != old_id)
        production = box.docker("inspect", "-f", "{{.Id}}", r.NAME)
        (path/".env").write_text("COMPOSE_FILE=compose.limiter.yaml\n")
        # A completely separate project, both images run only an HTTP stub.
        config = f"""name: {box.name}
services:
  {r.NAME}:
    container_name: {box.name}
    image: {old}
    network_mode: none
    read_only: true
    user: "65534:65534"
    cap_drop: [ALL]
    entrypoint: [node, -e]
    command:
      - |
        const http=require('http');
        process.on('SIGTERM',()=>process.exit(0));
        http.createServer((req,res)=>{{
          res.writeHead(process.env.TRIAL_STATUS === 'bad' ? 503 : 200);
          res.end();
        }}).listen(8089,'127.0.0.1');
"""
        box.override.write_text(config)
        # Bind the failure to the candidate image via a test-only node flag.
        real_start = box.start

        def start():
            condition = "bad" if box.configured() == bad else "good"
            (path/"trial.env").write_text("TRIAL_STATUS="+condition+"\n")
            real_start()

        box.start = start
        (path/"trial.env").write_text("TRIAL_STATUS=good\n")
        config = config.replace("    network_mode:", "    env_file: trial.env\n    network_mode:")
        box.override.write_text(config)
        try:
            box.start()
            r.wait_ready(box, old_id, "old", 5)
            result = r.deploy(box, path/"record", "old", bad, "bad", box.image(bad), 4)
            r.require(result == "ROLLED_BACK" and box.failures >= 1 and
                      box.current() == old_id and box.override.read_text() == config,
                      "Nem igazolt visszaállás")
        finally:
            box.docker("compose", "down", "--timeout", "3")
        r.require(production == box.docker("inspect", "-f", "{{.Id}}", r.NAME),
                  "Az éles konténer változott")
        print(json.dumps(dict(result=result, http503=box.failures, live_unchanged=True)))


if __name__ == "__main__":
    trial()
