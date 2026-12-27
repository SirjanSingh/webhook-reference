# Contributing

- One change per pull request. Say what changed, why, and how you checked it.
- New behaviour comes with a test that fails without it. Test through the HTTP interface where you can.
- No test sleeps or reads the real clock. `create_app` takes a `clock`: use the `clock` fixture and move it.
- `receive_order` does its checks from cheap to expensive. Say in the pull request why a new check goes where
  you put it.
- Error answers use `problem()`: a short code, and a sentence that tells the sender what to do.
- Settings go in `Settings` with a default, are read in `Settings.from_env`, and are listed in the README table.
- Never log or return a secret, a signature or a request body.
- No new dependency without a reason in the pull request.
- Run `uv run pytest -q` and `uv run ruff check .` before you open the pull request.
