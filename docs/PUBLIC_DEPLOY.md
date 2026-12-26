# Public deployment (Hugging Face Space + Neon Postgres)

Why this pair: both are free, need **no payment card**, and give a public HTTPS URL without any machine of yours staying on. Neon's free Postgres has no expiry (0.5 GB, compute scales to zero when idle). A free Space sleeps after 48 h without traffic; `.github/workflows/keepalive.yml` pings it every 4 hours so it does not. Nothing runs on your laptop or on `iit-node51`.

What I (the assistant) cannot do for you: create the two accounts or log in to them. That is the whole blocker. I never need a token in chat.

## Your steps (about 10 minutes)
1. **Neon** (https://neon.tech, sign in with GitHub): create a project, Postgres 16, region *AWS US East (N. Virginia)*. In *Connection details* choose the **pooled** connection string and copy it (it looks like `postgresql://user:password@ep-xxxx-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require`). Keep it private.
2. **Hugging Face** (https://huggingface.co, free account): Settings > Access Tokens > New token, role **Write**.
3. On this server, in a terminal (the token and the connection string go into the terminal, not into chat):
   ```bash
   cd /data1/zenith/project_acc/twiggy-genie
   PY=/data1/zenith/zenith_storage/amz_venv/bin/python        # has huggingface_hub
   /data1/zenith/zenith_storage/amz_venv/bin/huggingface-cli login            # paste the Write token at the prompt
   export NEON_DATABASE_URL='postgresql://...paste the pooled string...'
   $PY deploy/hf/deploy.py <your-hf-username>                  # creates the Space, stores DATABASE_URL as a Space secret, uploads the code
   ```
4. The Space builds (3-6 minutes: Docker build, then migrations and seeding against Neon). Watch the logs at `https://huggingface.co/spaces/<you>/twiggy-genie`. The URL is `https://<you>-twiggy-genie.hf.space`.
5. Send me the URL (it is public; no secrets). I run `deploy/verify_public.py <url>`, commit `docs/PUBLIC_DEMO_VERIFICATION.md`, put the URL in the README and the keepalive workflow, and re-check the checklist.

## What the public build does
`deploy/hf/Dockerfile`: same app, port 7860, user 1000, `APP_ENV=production`, rules provider (no model, no Ollama), **`EVAL_TOKEN_ENABLED=true`** (the hackathon's tests call `POST /api/eval/token`; the repository default is off), the demo-token limit raised to 600/min and the auth limit to 120/min because all callers share the platform proxy's address, one worker, migrations and idempotent seeding on start. The database is Neon only; the Space has no database credentials in the image, only the `DATABASE_URL` secret.

## Lifetime and risks (stated, not promised)
- Neon free project: persistent until you delete it or Neon changes its free tier; compute pauses after ~5 minutes idle and resumes in about a second (the keepalive pings also touch the database through `/health/ready`).
- Hugging Face free Space: persists while your account exists; sleeps after 48 h idle (prevented by the keepalive), a cold start after a restart takes about a minute. HF could change free-tier terms.
- The simulated orders live in Neon; a Space rebuild does not delete them.
- Not verified until you finish the steps and I run the script: everything public.

## Alternatives if you prefer
Render free web service + Neon works with the root `Dockerfile` (cold starts after 15 minutes idle; do not use Render's own free Postgres, it expires after 30 days, before 31 January). Oracle Cloud Always Free (a VM running `docker compose --profile https up`) needs a payment card for sign-up and a domain pointing at it.

## Update 2026-12-26: Hugging Face now requires PRO for Docker Spaces
`deploy/hf/deploy.py` was run with a real account and Hugging Face answered `402 Payment Required` ("hosting Gradio and Docker Spaces on free cpu-basic requires a PRO subscription"). No Space was created and nothing was paid. The Neon database (project `shiny-sound-95129469`, migrations at 0003) was prepared and is unaffected.

### Render path (free web service, same image, same Neon database)
1. https://render.com: sign up with GitHub (free; no card was needed for free web services at the time of writing, confirm on the sign-up page).
2. New > Blueprint > select `zzethh/twiggy-genie`. `render.yaml` defines the service. When prompted for `DATABASE_URL`, paste the Neon pooled connection string into Render's form (never into chat or Git).
3. After the build, the URL is `https://twiggy-genie-<suffix>.onrender.com`. Send it to the assistant.
4. In the GitHub repo set Actions variable `PUBLIC_URL` to that URL. `keepalive.yml` now pings every 10 minutes, which keeps a free Render service from idling out (it sleeps after 15 minutes without traffic); the monthly free instance hours (750) cover one always-on service.
