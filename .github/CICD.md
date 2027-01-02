# CI/CD

1. **Merge a `dev`** → `ci.yml` corre los tests en Linux, Windows y macOS.
2. **Si pasan** → se abre el PR `dev` → `main` (o se actualiza el que ya esté abierto).
3. **Una persona prueba la aplicación y aprueba** el PR (solo cuenta la de un owner, miembro o colaborador). Para tener paquetes que probar:
   Actions → *Build release packages* → *Run workflow* sobre `dev`.
4. **Merge a `main`** (con *merge commit*, no squash, para que `dev` no quede por delante) → `release.yml` vuelve a correr los tests, compila los 5 paquetes
   (Windows x64, Linux x64/ARM64, macOS ARM64/Intel) y publica `v<PYXIS_VERSION>` cuando un
   revisor autoriza el environment `release`.

Antes de compilar se comprueba que el commit sea el merge commit de un PR a `main`, que su contenido
sea el mismo que el del último commit del PR (si no, sincronizar `dev` con `main`), que haya una
aprobación de ese commit anterior al merge y que nadie con permiso tenga cambios solicitados.

### Tags

Normalmente no hace falta: el workflow crea el tag al publicar. Si se empuja a mano, tiene que ser
`v<PYXIS_VERSION>` sobre el merge commit de `main`; pasa las mismas comprobaciones y, si no las
cumple, falla. Una release publicada nunca se modifica: para corregirla hay que subir la versión.

## Antes de cada release

- Subir `PYXIS_VERSION` (`PyxisNodes/src/version.py`), `Pyxis_engine.lua` y `ui/version.js`.
  Si la versión ya está publicada, el merge a `main` no publica nada.
- Añadir `CHANGELOG_v<versión>.es.md` y `.en.md`. Las notas de la release salen de ahí.
  Para redactarlas a mano, crear `release_notes/v<versión>.md`.

## Configuración en GitHub (requiere admin, una sola vez)

1. Settings → Actions → General → *Workflow permissions* → activar
   **Allow GitHub Actions to create and approve pull requests**.
   Alternativa: secreto `PROMOTE_TOKEN` (token fine-grained con *Pull requests: write* y
   *Contents: read*); el PR saldrá a nombre del dueño del token, que no podrá aprobarlo.
2. Settings → Branches (o Rules) → proteger `main`: requerir PR, **1 aprobación**,
   descartar aprobaciones al llegar commits nuevos y bloquear pushes directos.

Sin el punto 2 GitHub permite mergear sin aprobación; el workflow no publicará la release
en ese caso, pero el código ya estará en `main`.
3. Settings → Rules → ruleset sobre `main`: además, **Require approval of the most recent
   reviewable push** y **Block force pushes**.
4. Settings → Rules → ruleset de tags `v*`: **Restrict updates** y **Restrict deletions**
   (no restringir la creación: el workflow crea el tag con `GITHUB_TOKEN`).
5. Settings → Environments → `release`: **Required reviewers** y, en *Deployment branches and
   tags*, solo `main` y `v*`. Si no se configura, el environment se crea sin protección.
6. Settings → General → *Releases* → **Enable release immutability**.

## Riesgos

- `PROMOTE_TOKEN`: quien pueda subir un workflow al repositorio puede leerlo y actuar como su
  dueño, incluso aprobar PR de otros en su nombre. Preferir no crearlo; si se usa, que sea de una
  cuenta sin permiso de revisión relevante, limitado a este repositorio y con caducidad.
- *Allow GitHub Actions to create and approve pull requests* también deja que un workflow
  **apruebe** PR con `GITHUB_TOKEN`. El workflow de release ignora las aprobaciones de bots, pero
  la protección de rama puede contarlas.
