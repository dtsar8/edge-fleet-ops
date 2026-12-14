# Mitwirken

Dieses Repo ist ein persönliches Portfolio-Projekt. Beiträge sind willkommen,
der Ablauf ist bewusst schlank:

1. **Issue** aus dem Baustein-Template anlegen (Problem, Definition of Done, Testplan).
2. **Branch** von `main`: `feat/<kurzname>` (z. B. `feat/docker-healthcheck`).
3. **Implementieren** inklusive Tests. Vor dem PR ausführen:
   `python3 -m unittest discover -s tasks/systemd-watchdog/tests`, `shellcheck`, `bats` (siehe Baustein-README).
4. **Vier-Rollen-Check** vor Commit, PR-Erstellung und Merge: HR-Guru
   (Anonymisierung), Recruiter, TechLead und TeamLead prüfen den Stand
   (Naming, Qualität, Übergabefähigkeit).
5. **Pull Request** mit ausgefüllter Vorlage (Problem, Lösung, Test, Grenzen).
6. **Merge** nach grüner CI, danach Tag (`vX.Y.Z`) auf den Merge-Commit.

## Regeln

- Commit-Messages: Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`), imperative Form.
- Keine echten IPs, Hosts, Zugangsdaten oder Firmendaten — nur Beispielwerte.
- Keine aufgeblasenen Claims: Zahlen nur mit reproduzierbarem Testlauf.
- Sprache: Deutsch primär, kurze englische Zusammenfassung pro Baustein.

Maintainer und Review-Owner: siehe `.github/CODEOWNERS`.
