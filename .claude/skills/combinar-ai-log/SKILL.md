---
name: combinar-ai-log
description: >
  Resuelve el conflicto de docs/ai-log.md cuando dos ramas agregaron entradas en paralelo, sin perder ninguna.
  Trigger: al fusionar main en una rama de PR y chocar docs/ai-log.md, o al fusionar varios PR de agentes seguidos.
license: MIT
metadata:
  version: "1.0"
---

## Cuándo usarla

- Un merge de `main` en la rama de un PR deja `docs/ai-log.md` en conflicto.
- Varias sesiones de agente terminaron a la vez y cada una sumó su entrada antes del mismo marcador.

No sirve para otros archivos. Si también choca `tasks.md` o código, resolvé eso a mano.

## Reglas

| Situación | Qué hacer |
|---|---|
| Solo choca `docs/ai-log.md` | Correr el script |
| El script termina con error | Frenar con `git merge --abort` y avisar: alguien editó, borró o repitió una entrada. Lo decide una persona |
| Hay otros archivos en conflicto | Resolverlos a mano; el script solo toca el log |
| La rama ya está publicada | Commit de merge y push normal. Nunca `--force` |

- Ninguna entrada se borra ni se reescribe: el log es evidencia del proceso.
- La entrada de la rama queda después de las de `main`, salvo que la rama también haya editado el resumen: ahí queda antes.

## Pasos

```bash
git merge --no-ff --no-commit origin/main
git diff --name-only --diff-filter=U          # tiene que decir solo docs/ai-log.md
python .claude/skills/combinar-ai-log/scripts/combinar_ai_log.py --revisar
python .claude/skills/combinar-ai-log/scripts/combinar_ai_log.py
git add docs/ai-log.md
git diff --cached origin/main -- docs/ai-log.md   # solo líneas agregadas
uv run pytest tests/test_ai_log.py
git commit
```

En el commit, los trailers van juntos en el último párrafo. Con una línea en blanco entre ellos, git no lee `Agente:` y el commit parece humano:

```
Merge branch 'main' into <rama>

Agente: Orquestador
Co-Authored-By: <modelo> <noreply@anthropic.com>
```

## Recursos

- Script: [scripts/combinar_ai_log.py](scripts/combinar_ai_log.py)
- Pruebas: `tests/test_skill_ai_log.py`
