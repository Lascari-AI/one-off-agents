# Initialize Workflow

Set up a new bank transition session.

## Input

Session name, for example:

```text
mercury-transition
```

If the user does not provide a name, use `mercury-transition`.

Real sessions should live under `data/`. If the provided name does not include a path, initialize `data/{session}`.

## Steps

1. Run:

```bash
python3 scripts/init_session.py --session "{session_path}"
```

2. Tell the user to drop statements into:

```text
{session_path}/source-statements/
```

3. Recommend this layout:

```text
{session_path}/source-statements/Bank of America Visa 1234/
{session_path}/source-statements/Amex 9876/
```

4. Tell the user the next step is intake.

## Behavior

- Do not overwrite an existing intake file.
- If statement files are already present, mention that intake can start.
