"""Le job de publication attend que GitHub marque la release « latest »."""
import json
import os
import subprocess
import tempfile
from pathlib import Path
from unittest import TestCase

RACINE = Path(__file__).resolve().parents[1]
COMMIT = "a" * 40
VERSION = json.loads((RACINE / "custom_components/hopla/manifest.json").read_text(encoding="utf-8"))["version"]
# GitHub simulé : la release existe, mais « latest » reste l'ancienne pendant $RETARD lectures.
CURL = """#!/bin/sh
case "$*" in
  *releases/tags/*) echo '{"draft": false, "prerelease": false}' ;;
  *releases/latest*)
    echo x >> "$DOSSIER/lectures"
    if [ "$(wc -l < "$DOSSIER/lectures")" -le "$RETARD" ]; then
      [ "$PANNE" = 1 ] && exit 22
      echo '{"tag_name": "v99.0.0"}'
    else echo "{\\"tag_name\\": \\"$LATEST\\"}"; fi ;;
  *) exit 1 ;;
esac
"""
GIT = f"""#!/bin/sh
case "$*" in
  *--tags*) printf '{COMMIT}\\trefs/tags/v{VERSION}\\n{COMMIT}\\trefs/tags/v99.1.0\\n' ;;
  *) printf '{COMMIT}\\trefs/tags/v99.1.0\\n' ;;
esac
"""


class PublicationTests(TestCase):
    def verifier(self, retard: int, attente: int = 900, latest: str = "v99.1.0", panne: int = 0):
        with tempfile.TemporaryDirectory() as dossier:
            for nom, contenu in {"curl": CURL, "git": GIT, "sleep": "#!/bin/sh\n"}.items():
                (Path(dossier) / nom).write_text(contenu, encoding="utf-8")
                (Path(dossier) / nom).chmod(0o755)
            env = {**os.environ, "PATH": f"{dossier}:{os.environ['PATH']}", "DOSSIER": dossier, "RETARD": str(retard),
                   "LATEST": latest, "PANNE": str(panne), "HOPLA_ATTENTE_MAX": str(attente), "HOPLA_HA_GITHUB": "x/y",
                   "CI_API_V4_URL": "https://gitlab.invalid", "CI_PROJECT_ID": "1"}
            return subprocess.run(["bash", "scripts/ci/publier_version.sh", "verifier"], cwd=RACINE, env=env,
                                  capture_output=True, text=True, timeout=30, check=False)

    def test_waits_for_the_latest_mark(self):
        for panne in (0, 1):
            result = self.verifier(retard=2, panne=panne)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("HACS propose v99.1.0", result.stdout)
            self.assertEqual(result.stdout.count("pas encore"), 2)

    def test_a_higher_latest_is_fine(self):
        self.assertIn("HACS propose v99.2.0", self.verifier(retard=0, latest="v99.2.0").stdout)

    def test_fails_when_the_mark_never_comes(self):
        result = self.verifier(retard=99, attente=0)
        self.assertEqual(result.returncode, 1)
        self.assertIn("est v99.0.0, pas v99.1.0", result.stdout)
